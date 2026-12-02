"""Phase 12 integration tests for cross-tenant isolation, RBAC, and API security headers."""

from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.core.security import hash_password
from app.core.security_middleware import auth_rate_limiter
from app.database.base import Base
from app.database.session import get_db
from app.integrations.registries.registry_factory import seed_registry_sources
from app.main import app
from app.models.company import Company, RegistrySource
from app.models.job_generation import Job
from app.models.rbac import Role, UserCompanyAccess, UserRole
from app.models.user import User
from app.services.rbac_seed import seed_roles_and_permissions


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    auth_rate_limiter.reset()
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
async def test_phase12_cross_tenant_isolation_and_security_headers(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _admin_user, admin_token = await _create_user(
        client, db_session, email="admin12@example.com", role_name="SUPER_ADMIN"
    )
    rep_user, rep_token = await _create_user(
        client, db_session, email="rep12@example.com", role_name="COMPANY_REPRESENTATIVE"
    )
    _viewer_user, viewer_token = await _create_user(
        client, db_session, email="viewer12@example.com", role_name="VIEWER"
    )

    reg = (await db_session.execute(select(RegistrySource))).scalars().first()
    assert reg is not None

    comp_a = Company(
        legal_name="Tenant Alpha Ltd",
        registration_number="P12-A-001",
        country_code="GB",
        company_status="active",
        source_id=reg.id,
        source_reference="REG-P12-A",
        lifecycle_status="ACTIVE_PAID_CLIENT",
    )
    comp_b = Company(
        legal_name="Tenant Beta Ltd",
        registration_number="P12-B-002",
        country_code="GB",
        company_status="active",
        source_id=reg.id,
        source_reference="REG-P12-B",
        lifecycle_status="ACTIVE_PAID_CLIENT",
    )
    db_session.add_all([comp_a, comp_b])
    await db_session.flush()

    db_session.add(UserCompanyAccess(user_id=rep_user.id, company_id=comp_a.id))
    job_b = Job(
        company_id=comp_b.id,
        title="Beta Backend Engineer",
        normalized_title="beta backend engineer",
        structured_data={"title": "Beta Backend Engineer"},
        employment_type="FULL_TIME",
        work_arrangement="REMOTE",
        location="London",
        status="DRAFT",
        current_version_number=1,
    )
    db_session.add(job_b)
    await db_session.commit()

    rep_headers = {"Authorization": f"Bearer {rep_token}"}
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. Unauthenticated access rejected
    unauth = await client.get("/api/v1/analytics/overview")
    assert unauth.status_code == 401

    # 2. Security headers & correlation ID present
    health_resp = await client.get("/api/v1/health")
    assert health_resp.status_code == 200
    assert health_resp.headers["X-Content-Type-Options"] == "nosniff"
    assert health_resp.headers["X-Frame-Options"] == "DENY"
    assert "X-Request-ID" in health_resp.headers

    # 3. Cross-tenant isolation on company analytics, jobs, and reports
    cross_analytics = await client.get(
        f"/api/v1/analytics/companies/{comp_b.id}", headers=rep_headers
    )
    assert cross_analytics.status_code == 403

    cross_job = await client.get(f"/api/v1/jobs/{job_b.id}", headers=rep_headers)
    assert cross_job.status_code == 403

    cross_report = await client.post(
        "/api/v1/reports/generate",
        headers=rep_headers,
        json={"report_type": "COMPANY_PERFORMANCE", "company_id": str(comp_b.id)},
    )
    assert cross_report.status_code == 403

    # 4. Global report download blocked for company-scoped rep
    admin_rep = await client.post(
        "/api/v1/reports/generate",
        headers=admin_headers,
        json={"report_type": "JOB_PUBLISHING"},
    )
    assert admin_rep.status_code == 201
    global_report_id = admin_rep.json()["id"]
    rep_dl_global = await client.get(
        f"/api/v1/reports/{global_report_id}/download", headers=rep_headers
    )
    assert rep_dl_global.status_code == 403

    # 5. Viewer cannot execute write operations
    viewer_write = await client.post(
        "/api/v1/reports/generate",
        headers=viewer_headers,
        json={"report_type": "COMPANY_PERFORMANCE", "company_id": str(comp_a.id)},
    )
    assert viewer_write.status_code == 403

    # 6. Oversized Content-Length rejected with 413
    oversized = await client.post(
        "/api/v1/auth/login",
        headers={"Content-Length": str(50 * 1024 * 1024)},
        content=b"{}",
    )
    assert oversized.status_code == 413
