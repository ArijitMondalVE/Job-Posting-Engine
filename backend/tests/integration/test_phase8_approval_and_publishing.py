import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.core.security import hash_password
from app.database.base import Base
from app.database.session import get_db
from app.integrations.publishing.providers.mock_provider import MockPublishingProvider
from app.integrations.registries.registry_factory import seed_registry_sources
from app.main import app
from app.models.audit import AuditLog
from app.models.company import Company, RegistrySource
from app.models.domain import Domain
from app.models.indeed import (
    IndeedCareerSiteReadiness,
    IndeedCommercialSubscription,
    IndeedEmployerMapping,
)
from app.models.job_generation import Job
from app.models.onboarding import (
    AuthorizationScope,
    CompanyAuthorization,
    CompanyRepresentative,
)
from app.models.publishing import JobApprovalAction, JobPublishingRequest
from app.models.rbac import Role, UserCompanyAccess, UserRole
from app.models.user import User
from app.services.publishing.publishing_service import (
    create_and_execute_publishing_request,
)
from app.services.publishing.reconciliation_service import (
    reconcile_publishing_request,
)
from app.services.rbac_seed import seed_roles_and_permissions
from app.workers.celery_app import celery_app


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


async def _seed_eligible_company(
    db: AsyncSession, *, reg_num: str = "01234567"
) -> Company:
    source = (await db.execute(select(RegistrySource).limit(1))).scalar_one()
    company = Company(
        legal_name="ELIGIBLE TECH LTD",
        registration_number=reg_num,
        country_code="GB",
        city="London",
        country="United Kingdom",
        industry_description="Software Engineering",
        company_status="active",
        source_id=source.id,
        source_reference=reg_num,
        lifecycle_status="ACTIVE_PAID_CLIENT",
    )
    db.add(company)
    await db.flush()

    domain = Domain(
        company_id=company.id,
        domain_name=f"eligible-{reg_num}.co.uk",
        normalized_domain_name=f"eligible-{reg_num}.co.uk",
        domain_status="ACTIVE",
        ownership_verification_status="VERIFIED",
    )
    db.add(domain)
    await db.flush()

    rep = CompanyRepresentative(
        company_id=company.id,
        full_name="Jane Director",
        business_email=f"jane-{reg_num}@eligible.co.uk",
        job_title="Director",
        representative_type="DIRECTOR",
        authority_verification_status="VERIFIED",
    )
    db.add(rep)
    await db.flush()

    auth = CompanyAuthorization(
        company_id=company.id,
        representative_id=rep.id,
        authorization_reference=f"AUTH-{reg_num}",
        authorization_status="APPROVED",
        authorization_version="2026-12.v1",
        authorized_at=datetime.now(UTC),
    )
    db.add(auth)
    await db.flush()
    db.add(
        AuthorizationScope(
            authorization_id=auth.id,
            scope_code="INDEED_DATA_SHARING",
            is_granted=True,
        )
    )
    db.add(
        IndeedCommercialSubscription(
            company_id=company.id,
            subscription_status="ACTIVE_PAID",
            verified_at=datetime.now(UTC),
        )
    )
    db.add(
        IndeedEmployerMapping(
            company_id=company.id,
            internal_employer_reference=f"emp-ref-{reg_num}",
            indeed_employer_id=f"indeed-emp-{reg_num}",
            employer_display_name="ELIGIBLE TECH LTD",
            mapping_status="MAPPED",
        )
    )
    db.add(
        IndeedCareerSiteReadiness(
            company_id=company.id,
            domain_id=domain.id,
            career_site_url=f"https://careers.eligible-{reg_num}.co.uk",
            career_site_status="READY",
            ownership_verified=True,
            publicly_accessible=True,
            is_job_source_of_truth=True,
        )
    )
    await db.commit()
    await db.refresh(company)
    return company


@pytest.mark.asyncio
async def test_phase8_approval_separation_of_duties_version_integrity_and_mock_publishing(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, submitter_token = await _create_user(
        client, db_session, email="submitter@example.com", role_name="JOB_MANAGER"
    )
    _, reviewer_token = await _create_user(
        client, db_session, email="reviewer@example.com", role_name="OPERATIONS_MANAGER"
    )
    company = await _seed_eligible_company(db_session, reg_num="01234567")

    sub_headers = {"Authorization": f"Bearer {submitter_token}"}
    rev_headers = {"Authorization": f"Bearer {reviewer_token}"}

    # 1. Generate v1 job
    gen_resp = await client.post(
        "/api/v1/job-generation/generate",
        headers=sub_headers,
        json={
            "company_id": str(company.id),
            "role_title": "Principal Backend Engineer",
            "skills": ["Python", "PostgreSQL", "FastAPI", "Docker"],
            "salary_min": 100000,
            "salary_max": 130000,
            "salary_currency": "GBP",
        },
    )
    assert gen_resp.status_code == 201
    job_id = gen_resp.json()["job"]["id"]

    # 2. Submit v1 for approval
    sub_resp = await client.post(
        f"/api/v1/jobs/{job_id}/submit-approval",
        headers=sub_headers,
        json={"submission_note": "Ready for review"},
    )
    assert sub_resp.status_code == 201
    approval_id = sub_resp.json()["id"]

    # Duplicate active submission prevented
    dup_sub = await client.post(
        f"/api/v1/jobs/{job_id}/submit-approval",
        headers=sub_headers,
        json={},
    )
    assert dup_sub.status_code == 409

    # 3. Separation of duties: submitter cannot approve their own submission
    self_approve = await client.post(
        f"/api/v1/approvals/{approval_id}/approve",
        headers=sub_headers,
        json={"comment": "Self approve"},
    )
    assert self_approve.status_code == 403

    # 4. Reviewer approves v1 (job becomes APPROVED, not auto-published)
    approve_resp = await client.post(
        f"/api/v1/approvals/{approval_id}/approve",
        headers=rev_headers,
        json={"comment": "Looks accurate and complete."},
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["approval_status"] == "APPROVED"

    # 5. Version integrity: manual edit creates v2; v2 cannot be published with v1's approval
    patch_resp = await client.patch(
        f"/api/v1/jobs/{job_id}",
        headers=sub_headers,
        json={"title": "Principal Distributed Systems Engineer"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["job"]["current_version_number"] == 2

    pub_v2_blocked = await client.post(
        f"/api/v1/jobs/{job_id}/publishing-requests",
        headers=sub_headers,
        json={"version_number": 2, "confirmed_by_user": True, "provider": "mock"},
    )
    assert pub_v2_blocked.status_code == 409

    # 6. Publish exact approved v1 with explicit user confirmation & idempotency
    pub_v1 = await client.post(
        f"/api/v1/jobs/{job_id}/publishing-requests",
        headers=sub_headers,
        json={
            "version_number": 1,
            "confirmed_by_user": True,
            "provider": "mock",
            "idempotency_key": "idem-pub-v1",
        },
    )
    assert pub_v1.status_code == 201
    assert pub_v1.json()["publishing_request"]["request_status"] == "PUBLISHED"
    assert pub_v1.json()["publishing_request"]["environment"] == "mock"

    # Idempotent replay
    pub_v1_replay = await client.post(
        f"/api/v1/jobs/{job_id}/publishing-requests",
        headers=sub_headers,
        json={
            "version_number": 1,
            "confirmed_by_user": True,
            "provider": "mock",
            "idempotency_key": "idem-pub-v1",
        },
    )
    assert pub_v1_replay.status_code == 201
    assert pub_v1_replay.json()["idempotent_replay"] is True

    # 7. Live Indeed publishing blocked when production gate is disabled
    live_blocked = await client.post(
        f"/api/v1/jobs/{job_id}/publishing-requests",
        headers=sub_headers,
        json={
            "version_number": 1,
            "confirmed_by_user": True,
            "provider": "indeed",
            "idempotency_key": "idem-pub-live",
        },
    )
    assert live_blocked.status_code == 409

    # 8. Expire published job
    exp_resp = await client.post(
        f"/api/v1/jobs/{job_id}/expire",
        headers=sub_headers,
        json={"reason": "Role filled"},
    )
    assert exp_resp.status_code == 200
    assert exp_resp.json()["request_status"] == "EXPIRED"

    # Verify append-only approval actions & audit logs
    actions = (
        await db_session.execute(
            select(JobApprovalAction).where(JobApprovalAction.approval_id == uuid.UUID(approval_id))
        )
    ).scalars().all()
    assert len(actions) == 2

    audits = (
        await db_session.execute(select(AuditLog.action))
    ).scalars().all()
    assert "job.approval.submitted" in audits
    assert "job.approval.approved" in audits
    assert "job.publishing.succeeded" in audits
    assert "job.publishing.expired" in audits


@pytest.mark.asyncio
async def test_phase8_unknown_outcome_reconciliation_and_tenant_isolation(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    submitter, submitter_token = await _create_user(
        client, db_session, email="sub2@example.com", role_name="JOB_MANAGER"
    )
    _, reviewer_token = await _create_user(
        client, db_session, email="rev2@example.com", role_name="OPERATIONS_MANAGER"
    )
    rep_user, rep_token = await _create_user(
        client, db_session, email="rep2@example.com", role_name="COMPANY_REPRESENTATIVE"
    )

    company = await _seed_eligible_company(db_session, reg_num="76543210")
    other_company = await _seed_eligible_company(db_session, reg_num="88889999")
    db_session.add(UserCompanyAccess(user_id=rep_user.id, company_id=other_company.id))
    await db_session.commit()
    await db_session.refresh(rep_user)

    sub_headers = {"Authorization": f"Bearer {submitter_token}"}
    rev_headers = {"Authorization": f"Bearer {reviewer_token}"}
    rep_headers = {"Authorization": f"Bearer {rep_token}"}

    gen_resp = await client.post(
        "/api/v1/job-generation/generate",
        headers=sub_headers,
        json={
            "company_id": str(company.id),
            "role_title": "Site Reliability Engineer",
            "skills": ["Python", "Kubernetes", "AWS", "Terraform"],
            "salary_min": 95000,
            "salary_max": 120000,
            "salary_currency": "GBP",
        },
    )
    job_id = gen_resp.json()["job"]["id"]
    sub_resp = await client.post(
        f"/api/v1/jobs/{job_id}/submit-approval", headers=sub_headers, json={}
    )
    approval_id = sub_resp.json()["id"]
    await client.post(
        f"/api/v1/approvals/{approval_id}/approve",
        headers=rev_headers,
        json={"comment": "Approved"},
    )

    # Tenant isolation: rep for other_company cannot access company's approval or publishing
    forbidden_approval = await client.get(
        f"/api/v1/approvals/{approval_id}", headers=rep_headers
    )
    assert forbidden_approval.status_code == 403

    # Unknown outcome followed by reconciliation
    job = (
        await db_session.execute(select(Job).where(Job.id == uuid.UUID(job_id)))
    ).scalar_one()
    pub_req, _ = await create_and_execute_publishing_request(
        db_session,
        job=job,
        actor_user_id=submitter.id,
        confirmed_by_user=True,
        provider_override="mock",
        provider_instance=MockPublishingProvider(scenario="unknown_outcome"),
    )
    assert pub_req.request_status == "PUBLISH_STATUS_UNKNOWN"

    reconciled = await reconcile_publishing_request(
        db_session,
        publishing_request=pub_req,
        actor_user_id=submitter.id,
        provider_instance=MockPublishingProvider(reconcile_outcome="published"),
    )
    assert reconciled.request_status == "PUBLISHED"
    assert isinstance(reconciled, JobPublishingRequest)

    # Celery task route check
    assert (
        celery_app.conf.task_routes["app.workers.publishing_tasks.execute_publishing_task"]["queue"]
        == "job_publishing"
    )
