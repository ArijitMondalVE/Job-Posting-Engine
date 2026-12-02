from collections.abc import AsyncGenerator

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


async def _seed_company(db: AsyncSession, reg_num: str = "01234567") -> Company:
    source = (
        await db.execute(
            select(RegistrySource).where(RegistrySource.code == "companies_house")
        )
    ).scalar_one()
    adapter = MockCompaniesHouseAdapter()
    company, _ = await company_discovery_service.upsert_company(
        db, source=source, data=await adapter.get_company_details(reg_num)
    )
    await db.commit()
    await db.refresh(company)
    return company


async def test_end_to_end_verification_consent_onboarding_and_security(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _ops, ops_tok = await _create_user(
        client, db_session, email="ops-p4@example.com", role_name="OPERATIONS_MANAGER"
    )
    rep_user, rep_tok = await _create_user(
        client, db_session, email="rep-p4@example.com", role_name="COMPANY_REPRESENTATIVE"
    )
    _, other_rep_tok = await _create_user(
        client, db_session, email="other-rep-p4@example.com", role_name="COMPANY_REPRESENTATIVE"
    )

    company = await _seed_company(db_session, "01234567")
    other_company = await _seed_company(db_session, "09876543")
    db_session.add(UserCompanyAccess(user_id=rep_user.id, company_id=company.id))
    await db_session.commit()
    await db_session.refresh(rep_user)

    # Cross-company access blocked for unrelated representative
    assert (
        await client.get(
            f"/api/v1/companies/{company.id}/verification",
            headers={"Authorization": f"Bearer {other_rep_tok}"},
        )
    ).status_code == 403
    assert (
        await client.get(
            f"/api/v1/companies/{other_company.id}/documents",
            headers={"Authorization": f"Bearer {rep_tok}"},
        )
    ).status_code == 403

    # 1. Start verification -> mock source routes to REQUIRES_REVIEW
    ver_res = await client.post(
        f"/api/v1/companies/{company.id}/verification/start",
        headers={"Authorization": f"Bearer {ops_tok}"},
    )
    assert ver_res.status_code == 200
    assert ver_res.json()["verification_status"] == "REQUIRES_REVIEW"
    ver_id = ver_res.json()["id"]

    # 2. Manual review approval by operations manager
    rev_res = await client.post(
        f"/api/v1/companies/{company.id}/verification/{ver_id}/review",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={"decision": "VERIFIED", "reason": "Confirmed against Companies House extract"},
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["verification_status"] == "VERIFIED"

    # 3. Representative added and authority approved
    rep_res = await client.post(
        f"/api/v1/companies/{company.id}/representatives",
        headers={"Authorization": f"Bearer {rep_tok}"},
        json={
            "full_name": "Jane Director",
            "business_email": "jane@albacore.co.uk",
            "job_title": "Managing Director",
            "representative_type": "DIRECTOR",
            "user_id": str(rep_user.id),
        },
    )
    assert rep_res.status_code == 201
    rep_id = rep_res.json()["id"]

    # Representative cannot approve their own authority
    assert (
        await client.post(
            f"/api/v1/companies/{company.id}/representatives/{rep_id}/review",
            headers={"Authorization": f"Bearer {rep_tok}"},
            json={"decision": "APPROVED", "notes": "Self approve attempt"},
        )
    ).status_code == 403

    rep_rev = await client.post(
        f"/api/v1/companies/{company.id}/representatives/{rep_id}/review",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={"decision": "APPROVED", "notes": "Director listed on register"},
    )
    assert rep_rev.status_code == 200
    assert rep_rev.json()["authority_verification_status"] == "APPROVED"

    # 4. Upload and review private PDF document
    doc_res = await client.post(
        f"/api/v1/companies/{company.id}/documents",
        headers={"Authorization": f"Bearer {rep_tok}"},
        data={"document_type": "CERTIFICATE_OF_INCORPORATION"},
        files={"file": ("cert.pdf", b"%PDF-1.4\n%sample", "application/pdf")},
    )
    assert doc_res.status_code == 201
    doc_id = doc_res.json()["id"]
    assert "storage_key" not in doc_res.json()

    doc_rev = await client.post(
        f"/api/v1/companies/{company.id}/documents/{doc_id}/review",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={"decision": "ACCEPTED"},
    )
    assert doc_rev.status_code == 200
    assert doc_rev.json()["document_status"] == "ACCEPTED"

    # Signed access URL works
    url_res = await client.post(
        f"/api/v1/companies/{company.id}/documents/{doc_id}/access-url",
        headers={"Authorization": f"Bearer {rep_tok}"},
    )
    assert url_res.status_code == 200
    dl_path = url_res.json()["access_url"].split("/api/v1")[-1]
    dl_res = await client.get(f"/api/v1{dl_path}")
    assert dl_res.status_code == 200
    assert dl_res.content.startswith(b"%PDF-1.4")

    # 5. Request authorization with independent scopes (not all scopes)
    auth_res = await client.post(
        f"/api/v1/companies/{company.id}/authorizations",
        headers={"Authorization": f"Bearer {rep_tok}"},
        json={
            "representative_id": rep_id,
            "selected_scopes": ["COMPANY_DATA_PROCESSING", "JOB_CREATION"],
            "consent_accepted": True,
            "consent_version": "2026-12.v1",
        },
    )
    assert auth_res.status_code == 201
    auth_id = auth_res.json()["id"]
    assert len(auth_res.json()["scopes"]) == 2
    assert all(not s["is_granted"] for s in auth_res.json()["scopes"])

    # Cannot complete onboarding before authorization is approved
    premature_onb = await client.post(
        f"/api/v1/companies/{company.id}/onboarding/complete",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={"notes": "Trying early"},
    )
    assert premature_onb.status_code == 409

    # Approve authorization
    auth_rev = await client.post(
        f"/api/v1/companies/{company.id}/authorizations/{auth_id}/review",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={"decision": "APPROVED", "notes": "Evidence verified"},
    )
    assert auth_rev.status_code == 200
    assert auth_rev.json()["authorization_status"] == "APPROVED"
    assert all(s["is_granted"] for s in auth_rev.json()["scopes"])

    # 6. Complete onboarding -> ONBOARDED (still cannot activate without payment_verified)
    onb_done = await client.post(
        f"/api/v1/companies/{company.id}/onboarding/complete",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={"notes": "All checklist items satisfied"},
    )
    assert onb_done.status_code == 200
    assert onb_done.json()["onboarding_status"] == "COMPLETED"

    act_unpaid = await client.post(
        f"/api/v1/companies/{company.id}/activate",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={"payment_verified": False, "reason": "No invoice settled"},
    )
    assert act_unpaid.status_code == 409

    act_ok = await client.post(
        f"/api/v1/companies/{company.id}/activate",
        headers={"Authorization": f"Bearer {ops_tok}"},
        json={"payment_verified": True, "reason": "Commercial agreement confirmed"},
    )
    assert act_ok.status_code == 200
    assert act_ok.json()["lifecycle_status"] == "ACTIVE_PAID_CLIENT"

    # 7. Individual scope revocation & consent withdrawal
    scope_rev = await client.post(
        f"/api/v1/companies/{company.id}/authorizations/{auth_id}/scopes/JOB_CREATION/revoke",
        headers={"Authorization": f"Bearer {rep_tok}"},
        json={"reason": "No longer needed"},
    )
    assert scope_rev.status_code == 200
    assert scope_rev.json()["is_granted"] is False

    consents_res = await client.get(
        f"/api/v1/companies/{company.id}/consents",
        headers={"Authorization": f"Bearer {rep_tok}"},
    )
    consent_id = consents_res.json()[0]["id"]
    withdraw_res = await client.post(
        f"/api/v1/companies/{company.id}/consents/{consent_id}/withdraw",
        headers={"Authorization": f"Bearer {rep_tok}"},
        json={"reason": "Withdrawing consent"},
    )
    assert withdraw_res.status_code == 200
    assert withdraw_res.json()["consent_status"] == "WITHDRAWN"

    # Audit logs recorded
    audits = (await db_session.execute(select(AuditLog))).scalars().all()
    assert len(audits) >= 10
