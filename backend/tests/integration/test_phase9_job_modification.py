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
from app.integrations.registries.registry_factory import seed_registry_sources
from app.main import app
from app.models.audit import AuditLog
from app.models.company import Company, RegistrySource
from app.models.onboarding import (
    AuthorizationScope,
    CompanyAuthorization,
    CompanyRepresentative,
)
from app.models.rbac import Role, UserCompanyAccess, UserRole
from app.models.user import User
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


async def _seed_authorized_company(
    db: AsyncSession, *, reg_num: str = "01234567"
) -> tuple[Company, CompanyAuthorization]:
    source = (await db.execute(select(RegistrySource).limit(1))).scalar_one()
    company = Company(
        legal_name="MOD TECH LTD",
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

    rep = CompanyRepresentative(
        company_id=company.id,
        full_name="Jane Director",
        business_email=f"jane-{reg_num}@modtech.co.uk",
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
    await db.commit()
    await db.refresh(company)
    await db.refresh(auth)
    return company, auth


@pytest.mark.asyncio
async def test_phase9_modification_remote_eligibility_comparison_and_phase8_gate(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, manager_token = await _create_user(
        client, db_session, email="mgr9@example.com", role_name="JOB_MANAGER"
    )
    _, reviewer_token = await _create_user(
        client, db_session, email="rev9@example.com", role_name="OPERATIONS_MANAGER"
    )
    company, auth = await _seed_authorized_company(db_session, reg_num="11223344")

    mgr_headers = {"Authorization": f"Bearer {manager_token}"}
    rev_headers = {"Authorization": f"Bearer {reviewer_token}"}

    # 1. Generate v1 ONSITE job and approve it via Phase 8
    gen_resp = await client.post(
        "/api/v1/job-generation/generate",
        headers=mgr_headers,
        json={
            "company_id": str(company.id),
            "role_title": "Backend Engineer",
            "workplace_type": "ONSITE",
            "skills": ["Python", "PostgreSQL", "FastAPI", "Docker"],
        },
    )
    assert gen_resp.status_code == 201
    job_id = gen_resp.json()["job"]["id"]
    v1_id = gen_resp.json()["version"]["id"]

    sub_resp = await client.post(
        f"/api/v1/jobs/{job_id}/submit-approval", headers=mgr_headers, json={}
    )
    app_id = sub_resp.json()["id"]
    await client.post(
        f"/api/v1/approvals/{app_id}/approve",
        headers=rev_headers,
        json={"comment": "v1 approved"},
    )

    # 2. Missing company policy cannot produce ELIGIBLE for REMOTE
    rem_missing = await client.post(
        f"/api/v1/jobs/{job_id}/remote-eligibility",
        headers=mgr_headers,
        json={"target_work_arrangement": "REMOTE"},
    )
    assert rem_missing.status_code == 200
    assert rem_missing.json()["result"] == "INSUFFICIENT_INFORMATION"

    # 3. Confirmed policy + regions -> ELIGIBLE for HYBRID
    rem_ok = await client.post(
        f"/api/v1/jobs/{job_id}/remote-eligibility",
        headers=mgr_headers,
        json={
            "target_work_arrangement": "HYBRID",
            "company_policy_permits": True,
            "eligible_regions": ["UK"],
        },
    )
    assert rem_ok.status_code == 200
    assert rem_ok.json()["result"] == "ELIGIBLE"

    # 4. Create ONSITE_TO_HYBRID proposal with idempotency
    prop_resp = await client.post(
        f"/api/v1/jobs/{job_id}/modifications",
        headers=mgr_headers,
        json={
            "proposal_type": "ONSITE_TO_HYBRID",
            "target_work_arrangement": "HYBRID",
            "company_policy_permits_target": True,
            "eligible_regions": ["UK"],
            "instructions": "Convert to hybrid with clear expectations.",
            "idempotency_key": "idem-mod-1",
        },
    )
    assert prop_resp.status_code == 201
    proposal_id = prop_resp.json()["proposal"]["id"]
    assert prop_resp.json()["idempotent_replay"] is False

    replay = await client.post(
        f"/api/v1/jobs/{job_id}/modifications",
        headers=mgr_headers,
        json={
            "proposal_type": "ONSITE_TO_HYBRID",
            "idempotency_key": "idem-mod-1",
        },
    )
    assert replay.status_code == 201
    assert replay.json()["idempotent_replay"] is True

    # 5. Accept proposal -> creates new immutable v2 in NEEDS_REVIEW (does NOT inherit v1 approval)
    acc_resp = await client.post(
        f"/api/v1/modifications/{proposal_id}/accept",
        headers=mgr_headers,
        json={"comment": "Accept hybrid draft"},
    )
    assert acc_resp.status_code == 200
    assert acc_resp.json()["new_version_number"] == 2
    assert acc_resp.json()["job_status"] == "NEEDS_REVIEW"
    v2_id = acc_resp.json()["new_version_id"]

    # v2 cannot be published without its own Phase 8 approval
    pub_v2_blocked = await client.post(
        f"/api/v1/jobs/{job_id}/publishing-requests",
        headers=mgr_headers,
        json={"version_number": 2, "confirmed_by_user": True, "provider": "mock"},
    )
    assert pub_v2_blocked.status_code == 409

    # 6. Compare v1 and v2
    cmp_resp = await client.get(
        f"/api/v1/jobs/{job_id}/compare?source_version_id={v1_id}&target_version_id={v2_id}",
        headers=mgr_headers,
    )
    assert cmp_resp.status_code == 200
    assert cmp_resp.json()["material_change_summary"]["is_material"] is True
    assert "WORK_ARRANGEMENT" in cmp_resp.json()["material_change_summary"]["categories"]

    # 7. Optimize endpoint + reject proposal
    opt_resp = await client.post(
        f"/api/v1/jobs/{job_id}/optimize",
        headers=mgr_headers,
        json={"instructions": "Improve readability."},
    )
    assert opt_resp.status_code == 201
    opt_id = opt_resp.json()["proposal"]["id"]
    rej_resp = await client.post(
        f"/api/v1/modifications/{opt_id}/reject",
        headers=mgr_headers,
        json={"comment": "Not needed"},
    )
    assert rej_resp.status_code == 200
    assert rej_resp.json()["status"] == "REJECTED"

    # 8. Authorization revocation blocks further modification processing
    auth.revoked_at = datetime.now(UTC)
    await db_session.commit()
    revoked_resp = await client.post(
        f"/api/v1/jobs/{job_id}/optimize",
        headers=mgr_headers,
        json={"instructions": "Should be blocked"},
    )
    assert revoked_resp.status_code == 403

    # Verify audit trail & Celery route
    audits = (await db_session.execute(select(AuditLog.action))).scalars().all()
    assert "job.modification.proposed" in audits
    assert "job.modification.accepted" in audits
    assert "job.modification.rejected" in audits
    assert (
        celery_app.conf.task_routes[
            "app.workers.job_modification_tasks.generate_modification_proposal"
        ]["queue"]
        == "job_modification"
    )


@pytest.mark.asyncio
async def test_phase9_tenant_isolation_and_permissions(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, mgr_token = await _create_user(
        client, db_session, email="mgr_iso@example.com", role_name="JOB_MANAGER"
    )
    rep_user, rep_token = await _create_user(
        client, db_session, email="rep_iso@example.com", role_name="COMPANY_REPRESENTATIVE"
    )
    _, viewer_token = await _create_user(
        client, db_session, email="viewer_iso@example.com", role_name="VIEWER"
    )

    company_a, _ = await _seed_authorized_company(db_session, reg_num="55556666")
    company_b, _ = await _seed_authorized_company(db_session, reg_num="77778888")
    db_session.add(UserCompanyAccess(user_id=rep_user.id, company_id=company_b.id))
    await db_session.commit()
    await db_session.refresh(rep_user)

    mgr_headers = {"Authorization": f"Bearer {mgr_token}"}
    rep_headers = {"Authorization": f"Bearer {rep_token}"}
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}

    gen_resp = await client.post(
        "/api/v1/job-generation/generate",
        headers=mgr_headers,
        json={"company_id": str(company_a.id), "role_title": "QA Engineer"},
    )
    job_a_id = gen_resp.json()["job"]["id"]

    # Rep for company B cannot modify company A's job
    cross_tenant = await client.post(
        f"/api/v1/jobs/{job_a_id}/optimize",
        headers=rep_headers,
        json={"instructions": "Cross tenant attempt"},
    )
    assert cross_tenant.status_code == 403

    # Viewer cannot create modification proposals
    viewer_create = await client.post(
        f"/api/v1/jobs/{job_a_id}/optimize",
        headers=viewer_headers,
        json={"instructions": "Viewer attempt"},
    )
    assert viewer_create.status_code == 403
