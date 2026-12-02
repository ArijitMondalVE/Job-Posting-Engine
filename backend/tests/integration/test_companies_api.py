import uuid
from collections.abc import AsyncGenerator
from unittest.mock import patch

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
from app.models.company import DiscoveryJob, RegistrySource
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


async def _create_and_login(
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


async def test_company_discovery_deduplication_and_filtering(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, jm_token = await _create_and_login(
        client, db_session, email="jm-disc@example.com", role_name="JOB_MANAGER"
    )
    _, viewer_token = await _create_and_login(
        client, db_session, email="viewer-disc@example.com", role_name="VIEWER"
    )

    # Unauthorized discovery rejected for VIEWER
    denied = await client.post(
        "/api/v1/companies/discover",
        headers={"Authorization": f"Bearer {viewer_token}"},
        json={
            "country_code": "GB",
            "registry_source": "companies_house",
            "search_query": "ALBACORE",
        },
    )
    assert denied.status_code == 403

    # Authenticated discovery creates DiscoveryJob (mocking Celery delay)
    with patch("app.api.v1.companies.discover_companies_task.delay") as mock_delay:
        res = await client.post(
            "/api/v1/companies/discover",
            headers={"Authorization": f"Bearer {jm_token}"},
            json={
                "country_code": "GB",
                "registry_source": "companies_house",
                "search_query": "ALBACORE",
            },
        )
    assert res.status_code == 202
    job_id = uuid.UUID(res.json()["id"])
    assert mock_delay.called

    # Execute discovery job against MockCompaniesHouseAdapter twice to verify deduplication
    job = (await db_session.execute(select(DiscoveryJob).where(DiscoveryJob.id == job_id))).scalar_one()
    source = (
        await db_session.execute(
            select(RegistrySource).where(RegistrySource.id == job.registry_source_id)
        )
    ).scalar_one()

    await company_discovery_service.execute_discovery_job(
        db_session, job=job, source=source, adapter=MockCompaniesHouseAdapter()
    )
    assert job.status == "COMPLETED"
    assert job.imported_count == 1
    assert job.updated_count == 0

    await company_discovery_service.execute_discovery_job(
        db_session, job=job, source=source, adapter=MockCompaniesHouseAdapter()
    )
    assert job.imported_count == 0
    assert job.updated_count == 1

    # List & filter companies
    list_res = await client.get(
        "/api/v1/companies",
        headers={"Authorization": f"Bearer {jm_token}"},
        params={"country_code": "GB", "search": "ALBACORE", "page": 1, "page_size": 10},
    )
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1
    company_id = list_res.json()["items"][0]["id"]

    # Company details endpoint
    detail_res = await client.get(
        f"/api/v1/companies/{company_id}",
        headers={"Authorization": f"Bearer {jm_token}"},
    )
    assert detail_res.status_code == 200
    assert detail_res.json()["registration_number"] == "01234567"
    assert len(detail_res.json()["provenance_records"]) == 2


async def test_company_representative_scope_and_csv_export(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, ops_token = await _create_and_login(
        client, db_session, email="ops@example.com", role_name="OPERATIONS_MANAGER"
    )
    rep, rep_token = await _create_and_login(
        client, db_session, email="rep-scope@example.com", role_name="COMPANY_REPRESENTATIVE"
    )

    source = (
        await db_session.execute(
            select(RegistrySource).where(RegistrySource.code == "companies_house")
        )
    ).scalar_one()
    adapter = MockCompaniesHouseAdapter()
    c1, _ = await company_discovery_service.upsert_company(
        db_session, source=source, data=await adapter.get_company_details("01234567")
    )
    c2, _ = await company_discovery_service.upsert_company(
        db_session, source=source, data=await adapter.get_company_details("09876543")
    )
    db_session.add(UserCompanyAccess(user_id=rep.id, company_id=c1.id))
    await db_session.commit()
    await db_session.refresh(rep)

    # Representative can access assigned company c1, forbidden on c2
    assert (
        await client.get(
            f"/api/v1/companies/{c1.id}",
            headers={"Authorization": f"Bearer {rep_token}"},
        )
    ).status_code == 200
    assert (
        await client.get(
            f"/api/v1/companies/{c2.id}",
            headers={"Authorization": f"Bearer {rep_token}"},
        )
    ).status_code == 403

    # List for representative returns only c1
    rep_list = await client.get(
        "/api/v1/companies",
        headers={"Authorization": f"Bearer {rep_token}"},
    )
    assert rep_list.json()["total"] == 1

    # CSV export allowed for OPERATIONS_MANAGER, forbidden for COMPANY_REPRESENTATIVE
    export_ok = await client.get(
        "/api/v1/companies/export",
        headers={"Authorization": f"Bearer {ops_token}"},
    )
    assert export_ok.status_code == 200
    assert "01234567" in export_ok.text

    export_denied = await client.get(
        "/api/v1/companies/export",
        headers={"Authorization": f"Bearer {rep_token}"},
    )
    assert export_denied.status_code == 403
