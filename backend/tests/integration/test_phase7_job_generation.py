import uuid
from collections.abc import AsyncGenerator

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
from app.models.job_generation import JobGenerationVersion
from app.models.rbac import Role, UserCompanyAccess, UserRole
from app.models.user import User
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


async def _seed_company(db: AsyncSession, reg_num: str = "01234567") -> Company:
    source = (
        await db.execute(select(RegistrySource).limit(1))
    ).scalar_one()
    company = Company(
        legal_name="ALBACORE TECHNOLOGY LTD" if reg_num == "01234567" else "BEACON SYSTEMS LTD",
        registration_number=reg_num,
        country_code="GB",
        city="London",
        country="United Kingdom",
        industry_description="Software Engineering",
        company_status="active",
        source_id=source.id,
        source_reference=reg_num,
        lifecycle_status="ONBOARDED",
    )
    db.add(company)
    await db.commit()
    await db.refresh(company)
    return company


@pytest.mark.asyncio
async def test_phase7_job_generation_lifecycle_versions_and_audit(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, manager_token = await _create_user(
        client, db_session, email="jobmgr@example.com", role_name="JOB_MANAGER"
    )
    company = await _seed_company(db_session)
    headers = {"Authorization": f"Bearer {manager_token}"}

    # 1. Generate job draft with idempotency key
    gen_resp = await client.post(
        "/api/v1/job-generation/generate",
        headers=headers,
        json={
            "company_id": str(company.id),
            "role_title": "Senior Platform Engineer",
            "department": "Infrastructure",
            "employment_type": "FULL_TIME",
            "workplace_type": "HYBRID",
            "skills": ["py", "postgres", "k8s"],
            "idempotency_key": "idem-phase7-1",
        },
    )
    assert gen_resp.status_code == 201
    body = gen_resp.json()
    job_id = body["job"]["id"]
    req_id = body["generation_request"]["id"]
    assert body["job"]["current_version_number"] == 1
    assert body["job"]["status"] == "GENERATED"
    assert body["quality_evaluation"]["overall_score"] >= 60
    assert body["idempotent_replay"] is False

    # 2. Idempotent replay returns same job
    replay_resp = await client.post(
        "/api/v1/job-generation/generate",
        headers=headers,
        json={
            "company_id": str(company.id),
            "role_title": "Senior Platform Engineer",
            "idempotency_key": "idem-phase7-1",
        },
    )
    assert replay_resp.status_code == 201
    assert replay_resp.json()["job"]["id"] == job_id
    assert replay_resp.json()["idempotent_replay"] is True

    # 3. Get generation request status
    req_resp = await client.get(
        f"/api/v1/job-generation/requests/{req_id}", headers=headers
    )
    assert req_resp.status_code == 200
    assert req_resp.json()["request_status"] == "COMPLETED"

    # 4. Manual edit creates immutable v2 (v1 remains unchanged)
    patch_resp = await client.patch(
        f"/api/v1/jobs/{job_id}",
        headers=headers,
        json={
            "title": "Staff Platform Engineer",
            "summary": (
                "Lead architecture and reliability for our distributed Python and PostgreSQL platform."
            ),
        },
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["job"]["current_version_number"] == 2
    assert patch_resp.json()["job"]["title"] == "Staff Platform Engineer"

    # 5. Regenerate creates immutable v3
    regen_resp = await client.post(
        f"/api/v1/jobs/{job_id}/regenerate",
        headers=headers,
        json={"additional_instructions": "Emphasize observability and SRE practices."},
    )
    assert regen_resp.status_code == 200
    assert regen_resp.json()["job"]["current_version_number"] == 3

    # 6. Validate & inspect versions + diff + quality
    val_resp = await client.post(f"/api/v1/jobs/{job_id}/validate", headers=headers)
    assert val_resp.status_code == 200
    assert val_resp.json()["job"]["status"] == "VALIDATED"

    versions_resp = await client.get(f"/api/v1/jobs/{job_id}/versions", headers=headers)
    assert versions_resp.status_code == 200
    assert len(versions_resp.json()) == 3

    v1_resp = await client.get(f"/api/v1/jobs/{job_id}/versions/1", headers=headers)
    assert v1_resp.status_code == 200
    assert v1_resp.json()["structured_output"]["title"] == "Senior Platform Engineer"

    diff_resp = await client.get(
        f"/api/v1/jobs/{job_id}/versions/diff?from_version=1&to_version=2",
        headers=headers,
    )
    assert diff_resp.status_code == 200
    assert "title" in diff_resp.json()["changed_fields"]

    quality_resp = await client.get(f"/api/v1/jobs/{job_id}/quality", headers=headers)
    assert quality_resp.status_code == 200
    assert quality_resp.json()["overall_score"] >= 60

    # 7. Duplicate check against a second similar job in the same company
    gen2_resp = await client.post(
        "/api/v1/job-generation/generate",
        headers=headers,
        json={
            "company_id": str(company.id),
            "role_title": "Sr. Platform Eng",
            "idempotency_key": "idem-phase7-2",
        },
    )
    assert gen2_resp.status_code == 201
    dup_resp = await client.post(
        f"/api/v1/jobs/{gen2_resp.json()['job']['id']}/duplicate-check",
        headers=headers,
    )
    assert dup_resp.status_code == 200
    assert dup_resp.json()["has_potential_duplicates"] is True

    # 8. Archive job & verify audit log
    arch_resp = await client.post(f"/api/v1/jobs/{job_id}/archive", headers=headers)
    assert arch_resp.status_code == 200
    assert arch_resp.json()["status"] == "ARCHIVED"

    audit_actions = (
        await db_session.execute(
            select(AuditLog.action).where(AuditLog.resource_id == str(job_id))
        )
    ).scalars().all()
    assert "job.generated" in audit_actions
    assert "job.edited_manually" in audit_actions
    assert "job.regenerated" in audit_actions
    assert "job.validated" in audit_actions
    assert "job.archived" in audit_actions

    versions_in_db = (
        await db_session.execute(
            select(JobGenerationVersion).where(
                JobGenerationVersion.job_id == uuid.UUID(job_id)
            )
        )
    ).scalars().all()
    assert len(versions_in_db) == 3


@pytest.mark.asyncio
async def test_phase7_tenant_isolation_and_rbac_enforcement(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    rep_user, rep_token = await _create_user(
        client, db_session, email="rep@example.com", role_name="COMPANY_REPRESENTATIVE"
    )
    _, viewer_token = await _create_user(
        client, db_session, email="viewer@example.com", role_name="VIEWER"
    )

    company_a = await _seed_company(db_session, "01234567")
    company_b = Company(
        legal_name="OTHER TENANT LTD",
        registration_number="99887766",
        country_code="GB",
        company_status="active",
        source_id=company_a.source_id,
        source_reference="99887766",
        lifecycle_status="DISCOVERED",
    )
    db_session.add(company_b)
    await db_session.flush()
    db_session.add(UserCompanyAccess(user_id=rep_user.id, company_id=company_a.id))
    await db_session.commit()
    await db_session.refresh(rep_user)

    rep_headers = {"Authorization": f"Bearer {rep_token}"}
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}

    # Viewer cannot generate jobs
    viewer_gen = await client.post(
        "/api/v1/job-generation/generate",
        headers=viewer_headers,
        json={"company_id": str(company_a.id), "role_title": "Analyst"},
    )
    assert viewer_gen.status_code == 403

    # Rep can generate for Company A
    rep_gen_a = await client.post(
        "/api/v1/job-generation/generate",
        headers=rep_headers,
        json={"company_id": str(company_a.id), "role_title": "Data Engineer"},
    )
    assert rep_gen_a.status_code == 201
    job_a_id = rep_gen_a.json()["job"]["id"]

    # Rep cannot generate or read for Company B
    rep_gen_b = await client.post(
        "/api/v1/job-generation/generate",
        headers=rep_headers,
        json={"company_id": str(company_b.id), "role_title": "Data Engineer"},
    )
    assert rep_gen_b.status_code == 403

    # Rep list only sees Company A jobs
    list_resp = await client.get("/api/v1/jobs", headers=rep_headers)
    assert list_resp.status_code == 200
    returned_ids = {item["id"] for item in list_resp.json()["items"]}
    assert job_a_id in returned_ids
