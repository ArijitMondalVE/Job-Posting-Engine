from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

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
from app.models.company import Company, RegistrySource
from app.models.onboarding import (
    AuthorizationScope,
    CompanyAuthorization,
    CompanyRepresentative,
)
from app.models.orchestration import (
    OutboxEvent,
    WorkflowExecution,
    WorkflowSchedule,
)
from app.models.rbac import Role, UserRole
from app.models.user import User
from app.orchestration.events.outbox_service import (
    dispatch_pending_outbox_events,
    record_outbox_event,
)
from app.orchestration.recovery.recovery_manager import recover_interrupted_workflows
from app.orchestration.scheduling.scheduler_service import dispatch_due_schedules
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


async def _seed_company(
    db: AsyncSession, *, reg_num: str = "01234567", lifecycle: str = "ACTIVE_PAID_CLIENT"
) -> tuple[Company, CompanyAuthorization]:
    source = (await db.execute(select(RegistrySource).limit(1))).scalar_one()
    company = Company(
        legal_name="ORCH TECH LTD",
        registration_number=reg_num,
        country_code="GB",
        city="London",
        country="United Kingdom",
        industry_description="Software Engineering",
        company_status="active",
        source_id=source.id,
        source_reference=reg_num,
        lifecycle_status=lifecycle,
    )
    db.add(company)
    await db.flush()
    rep = CompanyRepresentative(
        company_id=company.id,
        full_name="Jane Director",
        business_email=f"jane-{reg_num}@orch.co.uk",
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
async def test_phase10_workflow_execution_approval_checkpoint_outbox_and_recovery(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, ops_token = await _create_user(
        client, db_session, email="ops10@example.com", role_name="OPERATIONS_MANAGER"
    )
    _, admin_token = await _create_user(
        client, db_session, email="admin10@example.com", role_name="SUPER_ADMIN"
    )
    company, _auth = await _seed_company(db_session, reg_num="10101010")
    ops_headers = {"Authorization": f"Bearer {ops_token}"}
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. Create workflow with approval checkpoint + job generation
    wf_resp = await client.post(
        "/api/v1/automation/workflows",
        headers=ops_headers,
        json={
            "name": "Controlled Job Pipeline",
            "slug": "controlled-job-pipeline",
            "workflow_type": "JOB_GENERATION",
            "steps": [
                {
                    "step_key": "auth_check",
                    "name": "Check Auth",
                    "handler_type": "COMPANY_AUTHORIZATION_CHECK",
                    "execution_order": 1,
                },
                {
                    "step_key": "human_gate",
                    "name": "Approval Gate",
                    "handler_type": "JOB_APPROVAL_WAIT",
                    "dependencies": ["auth_check"],
                    "execution_order": 2,
                    "requires_human_approval": True,
                },
                {
                    "step_key": "gen_job",
                    "name": "Generate Job",
                    "handler_type": "JOB_GENERATION",
                    "dependencies": ["human_gate"],
                    "execution_order": 3,
                    "configuration": {"role_title": "Orchestrated Engineer"},
                },
            ],
        },
    )
    assert wf_resp.status_code == 201
    wf_id = wf_resp.json()["id"]

    # 2. Activate workflow
    act_resp = await client.post(
        f"/api/v1/automation/workflows/{wf_id}/activate", headers=ops_headers
    )
    assert act_resp.status_code == 200
    assert act_resp.json()["status"] == "ACTIVE"

    # 3. Execute workflow -> pauses at WAITING_FOR_APPROVAL
    exec_resp = await client.post(
        f"/api/v1/automation/workflows/{wf_id}/execute",
        headers=ops_headers,
        json={"company_id": str(company.id), "idempotency_key": "idem-exec-1"},
    )
    assert exec_resp.status_code == 201
    exec_id = exec_resp.json()["execution"]["id"]
    assert exec_resp.json()["execution"]["status"] == "WAITING_FOR_APPROVAL"

    # Idempotent replay
    replay = await client.post(
        f"/api/v1/automation/workflows/{wf_id}/execute",
        headers=ops_headers,
        json={"company_id": str(company.id), "idempotency_key": "idem-exec-1"},
    )
    assert replay.status_code == 201
    assert replay.json()["idempotent_replay"] is True

    # 4. Approve checkpoint using a different user (separation of duties)
    apps_resp = await client.get("/api/v1/automation/approvals", headers=ops_headers)
    app_id = apps_resp.json()[0]["id"]

    # Self-approval rejected
    self_app = await client.post(
        f"/api/v1/automation/approvals/{app_id}/approve",
        headers=ops_headers,
        json={"comment": "Self"},
    )
    assert self_app.status_code == 403

    # Admin approves -> execution resumes and completes
    app_ok = await client.post(
        f"/api/v1/automation/approvals/{app_id}/approve",
        headers=admin_headers,
        json={"comment": "Approved"},
    )
    assert app_ok.status_code == 200

    final_exec = await client.get(
        f"/api/v1/automation/executions/{exec_id}", headers=ops_headers
    )
    assert final_exec.json()["status"] == "COMPLETED"
    assert "gen_job" in final_exec.json()["result_data"]

    # 5. Outbox idempotency & dispatch
    _, _, dup1 = await record_outbox_event(
        db_session,
        event_type="COMPANY_VERIFIED",
        aggregate_type="company",
        aggregate_id=str(company.id),
        company_id=company.id,
        payload={"ok": True},
        correlation_id="corr-1",
        idempotency_key="outbox-dup-key",
    )
    _, _, dup2 = await record_outbox_event(
        db_session,
        event_type="COMPANY_VERIFIED",
        aggregate_type="company",
        aggregate_id=str(company.id),
        company_id=company.id,
        payload={"ok": True},
        correlation_id="corr-1",
        idempotency_key="outbox-dup-key",
    )
    assert dup1 is False
    assert dup2 is True
    dispatched = await dispatch_pending_outbox_events(db_session)
    assert dispatched >= 1

    # 6. Schedule creation & due dispatch
    sched_resp = await client.post(
        "/api/v1/automation/schedules",
        headers=ops_headers,
        json={
            "workflow_definition_id": wf_id,
            "company_id": str(company.id),
            "name": "Hourly Check",
            "schedule_type": "RECURRING",
            "interval_seconds": 3600,
        },
    )
    assert sched_resp.status_code == 201
    sched = (await db_session.execute(select(WorkflowSchedule))).scalar_one()
    sched.next_run_at = datetime.now(UTC) - timedelta(minutes=1)
    await db_session.commit()
    triggered = await dispatch_due_schedules(db_session)
    assert len(triggered) == 1

    # 7. Recovery manager recovers expired worker leases
    exec_obj = (
        await db_session.execute(
            select(WorkflowExecution).where(WorkflowExecution.status == "WAITING_FOR_APPROVAL")
        )
    ).scalars().first()
    if exec_obj is not None:
        exec_obj.status = "RUNNING"
        exec_obj.worker_lease_owner = "crashed-worker"
        exec_obj.worker_lease_expires_at = datetime.now(UTC) - timedelta(minutes=5)
        await db_session.commit()
        rec_summary = await recover_interrupted_workflows(db_session)
        assert rec_summary["recovered_leases"] >= 1

    # 8. Suspended company cannot start new workflows
    company.lifecycle_status = "SUSPENDED"
    await db_session.commit()
    blocked = await client.post(
        f"/api/v1/automation/workflows/{wf_id}/execute",
        headers=ops_headers,
        json={"company_id": str(company.id)},
    )
    assert blocked.status_code == 403

    # 9. Monitoring overview & Celery queue routing
    ov_resp = await client.get(
        "/api/v1/automation/monitoring/overview", headers=ops_headers
    )
    assert ov_resp.status_code == 200
    assert ov_resp.json()["total_workflows"] >= 1

    outbox_count = (await db_session.execute(select(OutboxEvent))).scalars().all()
    assert len(outbox_count) >= 1
    assert (
        celery_app.conf.task_routes["app.workers.orchestration_tasks.execute_workflow"][
            "queue"
        ]
        == "orchestration"
    )
