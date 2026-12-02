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
from app.integrations.registries.companies_house.adapter import MockCompaniesHouseAdapter
from app.integrations.registries.registry_factory import seed_registry_sources
from app.main import app
from app.models.audit import AuditLog
from app.models.company import Company, RegistrySource
from app.models.domain import Domain
from app.models.onboarding import AuthorizationScope, CompanyAuthorization, CompanyRepresentative
from app.models.rbac import Role, UserCompanyAccess, UserRole
from app.models.user import User
from app.services.company_discovery_service import company_discovery_service
from app.services.rbac_seed import seed_roles_and_permissions


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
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
        hashed_password=hash_password("Password123"),
        is_active=True,
        is_verified=True,
        is_superuser=(role_name == "SUPER_ADMIN"),
    )
    db.add(user)
    await db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    await db.commit()

    res = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": "Password123"}
    )
    return user, res.json()["access_token"]


async def _seed_onboarded_company(
    db: AsyncSession, *, reg_num: str, domain_name: str
) -> tuple[Company, Domain]:
    source = (
        await db.execute(
            select(RegistrySource).where(RegistrySource.code == "companies_house")
        )
    ).scalar_one()
    adapter = MockCompaniesHouseAdapter()
    company, _ = await company_discovery_service.upsert_company(
        db, source=source, data=await adapter.get_company_details(reg_num)
    )
    company.lifecycle_status = "ONBOARDED"
    await db.flush()

    rep = CompanyRepresentative(
        company_id=company.id,
        full_name="Jane Director",
        business_email="jane@albacore.co.uk",
        job_title="Director",
        representative_type="DIRECTOR",
        identity_verification_status="VERIFIED",
        authority_verification_status="APPROVED",
    )
    db.add(rep)
    await db.flush()

    auth = CompanyAuthorization(
        company_id=company.id,
        representative_id=rep.id,
        authorization_reference=f"AUTH-{uuid.uuid4().hex[:8].upper()}",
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
            granted_at=datetime.now(UTC),
        )
    )

    domain = Domain(
        company_id=company.id,
        domain_name=domain_name,
        normalized_domain_name=domain_name,
        domain_status="ACTIVE",
        ownership_verification_status="VERIFIED",
        management_status="MANAGED",
    )
    db.add(domain)
    await db.commit()
    await db.refresh(company)
    await db.refresh(domain)
    return company, domain


async def test_indeed_eligibility_mapping_opt_out_and_reconciliation(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _ops, ops_tok = await _create_user(
        client, db_session, email="ops-p6@example.com", role_name="OPERATIONS_MANAGER"
    )
    rep_user, rep_tok = await _create_user(
        client, db_session, email="rep-p6@example.com", role_name="COMPANY_REPRESENTATIVE"
    )

    c1, d1 = await _seed_onboarded_company(
        db_session, reg_num="01234567", domain_name="albacore-jobs.co.uk"
    )
    c2, _ = await _seed_onboarded_company(
        db_session, reg_num="09876543", domain_name="northstar-jobs.co.uk"
    )
    db_session.add(UserCompanyAccess(user_id=rep_user.id, company_id=c1.id))
    await db_session.commit()
    await db_session.refresh(rep_user)

    # Tenant isolation: rep cannot read c2
    assert (
        await client.get(
            f"/api/v1/companies/{c2.id}/indeed/eligibility",
            headers={"Authorization": f"Bearer {rep_tok}"},
        )
    ).status_code == 403

    # 1. Partner status & health check
    p_res = await client.get(
        "/api/v1/indeed/integration", headers={"Authorization": f"Bearer {ops_tok}"}
    )
    assert p_res.status_code == 200
    assert p_res.json()["production_publishing_enabled"] is False

    h_res = await client.post(
        "/api/v1/indeed/integration/health-check",
        headers={"Authorization": f"Bearer {ops_tok}"},
    )
    assert h_res.status_code == 200
    assert h_res.json()["healthy"] is True

    # 2. Initial eligibility evaluation -> INELIGIBLE (missing subscription, mapping, career site)
    ev1 = await client.post(
        f"/api/v1/companies/{c1.id}/indeed/eligibility/evaluate",
        headers={"Authorization": f"Bearer {ops_tok}"},
    )
    assert ev1.status_code == 200
    assert ev1.json()["outcome"] == "INELIGIBLE"
    assert "inactive_commercial_subscription" in ev1.json()["failed_checks"]

    # 3. Employer mapping & cross-company uniqueness
    m1 = await client.post(
        f"/api/v1/companies/{c1.id}/indeed/employer/mapping",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={
            "indeed_employer_id": "ind_emp_01234567",
            "employer_display_name": "ALBACORE TECHNOLOGY LTD",
            "employer_type": "DIRECT_EMPLOYER",
            "approve": True,
        },
    )
    assert m1.status_code == 201
    assert m1.json()["mapping_status"] == "MAPPED"

    # Cross-company duplicate Indeed employer ID blocked
    m_dup = await client.post(
        f"/api/v1/companies/{c2.id}/indeed/employer/mapping",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={
            "indeed_employer_id": "ind_emp_01234567",
            "employer_display_name": "NORTHSTAR",
            "employer_type": "DIRECT_EMPLOYER",
            "approve": True,
        },
    )
    assert m_dup.status_code == 409

    # 4. Subscription ACTIVE_PAID + Career Site READY -> eligibility passes (with partner review warning)
    sub_res = await client.put(
        f"/api/v1/companies/{c1.id}/indeed/subscription",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={"subscription_status": "ACTIVE_PAID", "source_system": "STRIPE_MANUAL"},
    )
    assert sub_res.status_code == 200

    cs_res = await client.put(
        f"/api/v1/companies/{c1.id}/indeed/career-site",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={
            "career_site_url": "https://albacore-jobs.co.uk/careers",
            "domain_id": str(d1.id),
            "publicly_accessible": True,
            "is_job_source_of_truth": True,
        },
    )
    assert cs_res.status_code == 200
    assert cs_res.json()["career_site_status"] == "READY"

    ev2 = await client.post(
        f"/api/v1/companies/{c1.id}/indeed/eligibility/evaluate",
        headers={"Authorization": f"Bearer {ops_tok}"},
    )
    assert ev2.status_code == 200
    assert ev2.json()["failed_checks"] == []
    assert ev2.json()["missing_requirements"] == []

    # 5. Reconciliation & sync checkpoints
    rec_res = await client.post(
        f"/api/v1/companies/{c1.id}/indeed/sync/reconcile",
        headers={"Authorization": f"Bearer {ops_tok}"},
    )
    assert rec_res.status_code == 200
    assert rec_res.json()["event_status"] == "COMPLETED"

    cp_res = await client.get(
        f"/api/v1/companies/{c1.id}/indeed/sync/checkpoints",
        headers={"Authorization": f"Bearer {rep_tok}"},
    )
    assert cp_res.status_code == 200
    assert len(cp_res.json()) == 1

    # 6. Opt-out blocks future activation
    opt_res = await client.post(
        f"/api/v1/companies/{c1.id}/indeed/integration/opt-out",
        headers={"Authorization": f"Bearer {rep_tok}"},
        json={"reason": "Client requested opt-out"},
    )
    assert opt_res.status_code == 200
    assert opt_res.json()["integration_status"] == "OPT_OUT_REQUESTED"

    reactivate = await client.post(
        f"/api/v1/companies/{c1.id}/indeed/integration/request",
        headers={"Authorization": f"Bearer {ops_tok}"},
    )
    assert reactivate.status_code == 409

    audits = (await db_session.execute(select(AuditLog))).scalars().all()
    assert len(audits) >= 5
