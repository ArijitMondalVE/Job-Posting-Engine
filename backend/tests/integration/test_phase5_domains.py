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
from app.models.company import Company, RegistrySource
from app.models.onboarding import (
    AuthorizationScope,
    CompanyAuthorization,
    CompanyRepresentative,
)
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


async def _seed_authorized_company(
    db: AsyncSession, *, reg_num: str, scopes: list[str]
) -> tuple[Company, CompanyAuthorization]:
    source = (
        await db.execute(
            select(RegistrySource).where(RegistrySource.code == "companies_house")
        )
    ).scalar_one()
    adapter = MockCompaniesHouseAdapter()
    company, _ = await company_discovery_service.upsert_company(
        db, source=source, data=await adapter.get_company_details(reg_num)
    )
    company.lifecycle_status = "AUTHORIZED"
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

    for code in scopes:
        db.add(
            AuthorizationScope(
                authorization_id=auth.id,
                scope_code=code,
                is_granted=True,
                granted_at=datetime.now(UTC),
            )
        )
    await db.commit()
    await db.refresh(company)
    return company, auth


async def test_domain_ownership_dns_execution_rollback_and_email(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _ops1, ops1_tok = await _create_user(
        client, db_session, email="ops1-p5@example.com", role_name="OPERATIONS_MANAGER"
    )
    _ops2, ops2_tok = await _create_user(
        client, db_session, email="ops2-p5@example.com", role_name="OPERATIONS_MANAGER"
    )
    rep_user, rep_tok = await _create_user(
        client, db_session, email="rep-p5@example.com", role_name="COMPANY_REPRESENTATIVE"
    )

    company, auth = await _seed_authorized_company(
        db_session,
        reg_num="01234567",
        scopes=[
            "COMPANY_DATA_PROCESSING",
            "COMPANY_DATA_STORAGE",
            "DOMAIN_MANAGEMENT",
            "DNS_CONFIGURATION",
            "BUSINESS_EMAIL_CONFIGURATION",
        ],
    )
    other_company, _ = await _seed_authorized_company(
        db_session,
        reg_num="09876543",
        scopes=["COMPANY_DATA_PROCESSING", "COMPANY_DATA_STORAGE", "DOMAIN_MANAGEMENT"],
    )
    db_session.add(UserCompanyAccess(user_id=rep_user.id, company_id=company.id))
    await db_session.commit()
    await db_session.refresh(rep_user)

    # 1. Create domain
    dom_res = await client.post(
        f"/api/v1/companies/{company.id}/domains",
        headers={"Authorization": f"Bearer {rep_tok}"},
        json={"domain_name": "albacore-tech.co.uk"},
    )
    assert dom_res.status_code == 201
    domain_id = dom_res.json()["id"]

    # Duplicate domain claimed by another company is rejected
    dup_res = await client.post(
        f"/api/v1/companies/{other_company.id}/domains",
        headers={"Authorization": f"Bearer {ops1_tok}"},
        json={"domain_name": "ALBACORE-TECH.co.uk"},
    )
    assert dup_res.status_code == 409

    # Provider connection blocked before ownership verification
    premature_conn = await client.post(
        f"/api/v1/companies/{company.id}/domains/{domain_id}/provider-connections",
        headers={"Authorization": f"Bearer {ops1_tok}"},
        json={"provider_type": "DNS", "provider_name": "mock_dns"},
    )
    assert premature_conn.status_code == 409

    # 2. Issue & verify ownership TXT challenge
    chal_res = await client.post(
        f"/api/v1/companies/{company.id}/domains/{domain_id}/ownership-verification",
        headers={"Authorization": f"Bearer {rep_tok}"},
    )
    assert chal_res.status_code == 201
    challenge_val = chal_res.json()["challenge_value"]

    check_res = await client.post(
        f"/api/v1/companies/{company.id}/domains/{domain_id}/ownership-verification/check",
        headers={"Authorization": f"Bearer {rep_tok}"},
        json={"observed_txt_records": [challenge_val]},
    )
    assert check_res.status_code == 200
    assert check_res.json()["verification_status"] == "VERIFIED"

    # 3. Connect DNS provider & sync existing records
    conn_res = await client.post(
        f"/api/v1/companies/{company.id}/domains/{domain_id}/provider-connections",
        headers={"Authorization": f"Bearer {ops1_tok}"},
        json={"provider_type": "DNS", "provider_name": "mock_dns"},
    )
    assert conn_res.status_code == 201
    assert "credential_reference" not in conn_res.json()

    sync_res = await client.post(
        f"/api/v1/companies/{company.id}/domains/{domain_id}/dns/sync",
        headers={"Authorization": f"Bearer {ops1_tok}"},
    )
    assert sync_res.status_code == 200
    assert len(sync_res.json()["records"]) >= 1

    # 4. Configure email -> generates DNS change plan (PENDING_APPROVAL)
    email_res = await client.post(
        f"/api/v1/companies/{company.id}/domains/{domain_id}/email/configurations",
        headers={"Authorization": f"Bearer {ops1_tok}"},
        json={"email_provider": "mock_email"},
    )
    assert email_res.status_code == 201
    config_id = email_res.json()["configuration"]["id"]
    plan_id = email_res.json()["dns_change_plan"]["id"]

    # Unapproved plan cannot execute
    unapproved_exec = await client.post(
        f"/api/v1/companies/{company.id}/domains/{domain_id}/dns/change-plans/{plan_id}/execute",
        headers={"Authorization": f"Bearer {ops2_tok}"},
    )
    assert unapproved_exec.status_code == 409

    # Separation of duties: creator ops1 cannot approve their own plan
    self_approve = await client.post(
        f"/api/v1/companies/{company.id}/domains/{domain_id}/dns/change-plans/{plan_id}/approve",
        headers={"Authorization": f"Bearer {ops1_tok}"},
        json={"confirm_destructive": False},
    )
    assert self_approve.status_code == 403

    # ops2 approves & executes
    app_res = await client.post(
        f"/api/v1/companies/{company.id}/domains/{domain_id}/dns/change-plans/{plan_id}/approve",
        headers={"Authorization": f"Bearer {ops2_tok}"},
        json={"confirm_destructive": False},
    )
    assert app_res.status_code == 200
    assert app_res.json()["change_status"] == "APPROVED"

    exec_res = await client.post(
        f"/api/v1/companies/{company.id}/domains/{domain_id}/dns/change-plans/{plan_id}/execute",
        headers={"Authorization": f"Bearer {ops2_tok}"},
    )
    assert exec_res.status_code == 200
    assert exec_res.json()["change_status"] == "COMPLETED"

    # 5. Verify email DNS configuration -> ACTIVE
    ver_email = await client.post(
        f"/api/v1/companies/{company.id}/domains/{domain_id}/email/configurations/{config_id}/verify",
        headers={"Authorization": f"Bearer {ops1_tok}"},
    )
    assert ver_email.status_code == 200
    assert ver_email.json()["configuration_status"] == "ACTIVE"
    assert ver_email.json()["mx_verified"] is True
    assert ver_email.json()["spf_verified"] is True
    assert ver_email.json()["dkim_verified"] is True
    assert ver_email.json()["dmarc_verified"] is True

    # 6. Rollback DNS plan
    rb_res = await client.post(
        f"/api/v1/companies/{company.id}/domains/{domain_id}/dns/change-plans/{plan_id}/rollback",
        headers={"Authorization": f"Bearer {ops2_tok}"},
    )
    assert rb_res.status_code == 200
    assert rb_res.json()["change_status"] == "ROLLED_BACK"

    # 7. Revoking authorization immediately blocks new DNS operations
    await client.post(
        f"/api/v1/companies/{company.id}/authorizations/{auth.id}/revoke",
        headers={"Authorization": f"Bearer {rep_tok}"},
        json={"reason": "Revoking access"},
    )
    blocked_sync = await client.post(
        f"/api/v1/companies/{company.id}/domains/{domain_id}/dns/sync",
        headers={"Authorization": f"Bearer {ops1_tok}"},
    )
    assert blocked_sync.status_code == 403
