from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.analytics.alerts.alert_service import raise_or_deduplicate_alert
from app.analytics.reports.report_service import process_due_scheduled_reports
from app.core.config import get_settings
from app.core.security import hash_password
from app.database.base import Base
from app.database.session import get_db
from app.integrations.registries.registry_factory import seed_registry_sources
from app.main import app
from app.models.analytics import ScheduledReport
from app.models.audit import AuditLog
from app.models.company import Company, RegistrySource
from app.models.job_generation import Job, JobGenerationVersion
from app.models.publishing import JobPublishingRequest
from app.models.rbac import Role, UserCompanyAccess, UserRole
from app.models.user import User
from app.services.rbac_seed import seed_roles_and_permissions


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False
    )
    async with session_factory() as session:
        await seed_roles_and_permissions(session)
        await seed_registry_sources(session, get_settings())
        yield session

    await engine.dispose()


@pytest.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()


async def _create_user(
    client: AsyncClient, db: AsyncSession, *, email: str, role_name: str
) -> tuple[User, str]:
    role = (await db.execute(select(Role).where(Role.name == role_name))).scalar_one()
    user = User(
        email=email,
        full_name=f"{role_name} User",
        hashed_password=hash_password("StrongPass123!"),
        is_active=True,
    )
    db.add(user)
    await db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    await db.commit()
    await db.refresh(user)

    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPass123!"},
    )
    assert login_resp.status_code == 200
    return user, login_resp.json()["access_token"]


@pytest.mark.asyncio
async def test_phase11_analytics_isolation_alerts_health_and_reports(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _admin_user, admin_token = await _create_user(
        client, db_session, email="admin11@example.com", role_name="SUPER_ADMIN"
    )
    rep_user, rep_token = await _create_user(
        client, db_session, email="rep11@example.com", role_name="COMPANY_REPRESENTATIVE"
    )

    source = (await db_session.execute(select(RegistrySource).limit(1))).scalar_one()
    comp_a = Company(
        legal_name="ANALYTICS CO A",
        registration_number="A1111111",
        country_code="GB",
        company_status="active",
        source_id=source.id,
        source_reference="A1111111",
        lifecycle_status="ACTIVE_PAID_CLIENT",
    )
    comp_b = Company(
        legal_name="ANALYTICS CO B",
        registration_number="B2222222",
        country_code="GB",
        company_status="active",
        source_id=source.id,
        source_reference="B2222222",
        lifecycle_status="DISCOVERED",
    )
    db_session.add_all([comp_a, comp_b])
    await db_session.flush()
    db_session.add(UserCompanyAccess(user_id=rep_user.id, company_id=comp_a.id))

    # Create a job + version + publishing requests (1 PUBLISHED, 1 UNKNOWN)
    job = Job(
        company_id=comp_a.id,
        title="Data Analyst",
        normalized_title="data analyst",
        structured_data={"title": "Data Analyst"},
        employment_type="FULL_TIME",
        work_arrangement="HYBRID",
        location="London",
        status="PUBLISHED",
        current_version_number=1,
    )
    db_session.add(job)
    await db_session.flush()
    ver = JobGenerationVersion(
        job_id=job.id,
        version_number=1,
        structured_output={"title": "Data Analyst"},
        provenance_metadata={},
        provider_metadata={},
        validation_result={"is_valid": True},
        quality_score=82,
    )
    db_session.add(ver)
    await db_session.flush()

    db_session.add_all(
        [
            JobPublishingRequest(
                job_id=job.id,
                job_version_id=ver.id,
                company_id=comp_a.id,
                provider="mock",
                environment="mock",
                operation="PUBLISH",
                request_status="PUBLISHED",
                idempotency_key="pub-ok-11",
                confirmed_by_user=True,
            ),
            JobPublishingRequest(
                job_id=job.id,
                job_version_id=ver.id,
                company_id=comp_a.id,
                provider="mock",
                environment="mock",
                operation="PUBLISH",
                request_status="PUBLISH_STATUS_UNKNOWN",
                idempotency_key="pub-unk-11",
                confirmed_by_user=True,
            ),
        ]
    )
    await db_session.commit()
    await db_session.refresh(rep_user)

    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    rep_headers = {"Authorization": f"Bearer {rep_token}"}

    # 1. Platform overview (SUPER_ADMIN) distinguishes confirmed vs unknown
    ov_resp = await client.get("/api/v1/analytics/overview", headers=admin_headers)
    assert ov_resp.status_code == 200
    assert ov_resp.json()["total_registered_companies"] == 2
    assert ov_resp.json()["confirmed_published_jobs"] == 1
    assert ov_resp.json()["jobs_requiring_reconciliation"] == 1

    # 2. Publishing analytics excludes unknown from confirmation rate denominator
    pub_resp = await client.get("/api/v1/analytics/publishing", headers=admin_headers)
    assert pub_resp.status_code == 200
    assert pub_resp.json()["confirmed_published"] == 1
    assert pub_resp.json()["unknown_reconciliation_backlog"] == 1
    assert pub_resp.json()["publishing_confirmation_rate"] == 1.0

    # 3. Company representative scoped to comp_a and denied comp_b
    rep_comp_a = await client.get(
        f"/api/v1/analytics/companies/{comp_a.id}", headers=rep_headers
    )
    assert rep_comp_a.status_code == 200
    rep_comp_b = await client.get(
        f"/api/v1/analytics/companies/{comp_b.id}", headers=rep_headers
    )
    assert rep_comp_b.status_code == 403

    # 4. System health check (DB healthy; Redis likely unavailable in test env)
    health_resp = await client.get("/api/v1/monitoring/health", headers=admin_headers)
    assert health_resp.status_code == 200
    assert health_resp.json()["database"]["status"] == "HEALTHY"

    # 5. Alert deduplication, acknowledge & resolve
    _, dup_false = await raise_or_deduplicate_alert(
        db_session,
        alert_type="PUBLISHING_RECONCILIATION_BACKLOG",
        severity="WARNING",
        title="Backlog",
        description="1 unknown",
        source_id="global",
    )
    alert_obj, dup_true = await raise_or_deduplicate_alert(
        db_session,
        alert_type="PUBLISHING_RECONCILIATION_BACKLOG",
        severity="WARNING",
        title="Backlog",
        description="1 unknown",
        source_id="global",
    )
    assert dup_false is False
    assert dup_true is True
    assert alert_obj.occurrence_count == 2

    ack_resp = await client.post(
        f"/api/v1/monitoring/alerts/{alert_obj.id}/acknowledge",
        headers=admin_headers,
        json={"comment": "Investigating"},
    )
    assert ack_resp.status_code == 200
    assert ack_resp.json()["status"] == "ACKNOWLEDGED"

    res_resp = await client.post(
        f"/api/v1/monitoring/alerts/{alert_obj.id}/resolve",
        headers=admin_headers,
        json={"comment": "Resolved"},
    )
    assert res_resp.status_code == 200
    assert res_resp.json()["status"] == "RESOLVED"

    # 6. CSV Report generation, download & audit trail
    rep_gen = await client.post(
        "/api/v1/reports/generate",
        headers=rep_headers,
        json={"report_type": "COMPANY_PERFORMANCE", "company_id": str(comp_a.id)},
    )
    assert rep_gen.status_code == 201
    report_id = rep_gen.json()["id"]

    dl_resp = await client.get(
        f"/api/v1/reports/{report_id}/download", headers=rep_headers
    )
    assert dl_resp.status_code == 200
    assert "ANALYTICS CO A" in dl_resp.text

    # 7. Scheduled report execution
    sched_resp = await client.post(
        "/api/v1/reports/schedules",
        headers=admin_headers,
        json={
            "name": "Daily Summary",
            "report_type": "JOB_PUBLISHING",
            "frequency": "DAILY",
        },
    )
    assert sched_resp.status_code == 201
    sched = (await db_session.execute(select(ScheduledReport))).scalar_one()
    sched.next_execution_at = datetime.now(UTC) - timedelta(minutes=5)
    await db_session.commit()
    due_ids = await process_due_scheduled_reports(db_session)
    assert len(due_ids) == 1

    audits = (await db_session.execute(select(AuditLog.action))).scalars().all()
    assert "analytics.report.generated" in audits
    assert "analytics.report.downloaded" in audits
    assert "analytics.alert.acknowledged" in audits
    assert "analytics.alert.resolved" in audits
