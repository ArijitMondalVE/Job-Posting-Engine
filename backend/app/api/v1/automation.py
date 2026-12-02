"""FastAPI router for Automation Orchestration Engine endpoints."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import (
    enforce_company_scope,
    require_permissions,
    verify_csrf_if_cookie_auth,
)
from app.database.session import get_db
from app.models.orchestration import (
    WorkflowApproval,
    WorkflowDefinition,
    WorkflowExecution,
    WorkflowSchedule,
    WorkflowStepExecution,
)
from app.models.user import User
from app.orchestration.engine.dependency_resolver import WorkflowDependencyError
from app.orchestration.engine.execution_engine import (
    OrchestrationError,
    decide_workflow_approval,
    execute_workflow_steps,
    start_workflow_execution,
)
from app.orchestration.engine.state_machine import (
    InvalidOrchestrationTransitionError,
    transition_execution_status,
    transition_step_status,
)
from app.orchestration.monitoring.monitoring_service import (
    get_monitoring_overview,
    list_failed_executions,
    list_recent_events,
)
from app.orchestration.scheduling.scheduler_service import (
    ScheduleError,
    create_workflow_schedule,
    validate_schedule_config,
)
from app.orchestration.services.workflow_service import (
    WorkflowDefinitionError,
    change_workflow_definition_status,
    create_workflow_definition,
    get_workflow_definition,
    update_workflow_definition_version,
)
from app.schemas.orchestration import (
    CreateScheduleRequest,
    CreateWorkflowRequest,
    ExecuteWorkflowRequest,
    UpdateScheduleRequest,
    UpdateWorkflowRequest,
    WorkflowApprovalDecisionRequest,
    WorkflowApprovalOut,
    WorkflowDefinitionOut,
    WorkflowEventOut,
    WorkflowExecuteResponse,
    WorkflowExecutionOut,
    WorkflowScheduleOut,
    WorkflowStepExecutionOut,
)
from app.services.auth_service import extract_user_rbac

router = APIRouter(prefix="/automation", tags=["automation-orchestration"])


def _scope_company_if_present(user: User, company_id: uuid.UUID | None) -> None:
    if company_id is not None:
        enforce_company_scope(user, company_id)


# --- Workflow Definitions ---


@router.post(
    "/workflows",
    response_model=WorkflowDefinitionOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_workflow_endpoint(
    payload: CreateWorkflowRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.workflows.create"))
    ],
) -> WorkflowDefinitionOut:
    verify_csrf_if_cookie_auth(request)
    try:
        wf = await create_workflow_definition(
            db,
            name=payload.name,
            slug=payload.slug,
            description=payload.description,
            workflow_type=payload.workflow_type,
            trigger_type=payload.trigger_type,
            configuration=payload.configuration,
            steps=[s.model_dump() for s in payload.steps],
            actor_user_id=current_user.id,
        )
    except (WorkflowDefinitionError, WorkflowDependencyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    return WorkflowDefinitionOut.model_validate(wf)


@router.get("/workflows", response_model=list[WorkflowDefinitionOut])
async def list_workflows_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_permissions("automation.workflows.read"))],
    workflow_status: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[WorkflowDefinitionOut]:
    stmt = (
        select(WorkflowDefinition)
        .options(selectinload(WorkflowDefinition.steps))
        .order_by(WorkflowDefinition.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    if workflow_status:
        stmt = stmt.where(WorkflowDefinition.status == workflow_status)
    items = (await db.execute(stmt)).scalars().all()
    return [WorkflowDefinitionOut.model_validate(i) for i in items]


@router.get("/workflows/{workflow_id}", response_model=WorkflowDefinitionOut)
async def get_workflow_endpoint(
    workflow_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_permissions("automation.workflows.read"))],
) -> WorkflowDefinitionOut:
    wf = await get_workflow_definition(db, workflow_id)
    if wf is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found"
        )
    return WorkflowDefinitionOut.model_validate(wf)


@router.put("/workflows/{workflow_id}", response_model=WorkflowDefinitionOut)
async def update_workflow_endpoint(
    workflow_id: uuid.UUID,
    payload: UpdateWorkflowRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.workflows.update"))
    ],
) -> WorkflowDefinitionOut:
    verify_csrf_if_cookie_auth(request)
    existing = await get_workflow_definition(db, workflow_id)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found"
        )
    try:
        new_ver = await update_workflow_definition_version(
            db,
            existing=existing,
            name=payload.name,
            description=payload.description,
            trigger_type=payload.trigger_type,
            configuration=payload.configuration,
            steps=[s.model_dump() for s in payload.steps],
            actor_user_id=current_user.id,
        )
    except (WorkflowDefinitionError, WorkflowDependencyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    return WorkflowDefinitionOut.model_validate(new_ver)


@router.post("/workflows/{workflow_id}/activate", response_model=WorkflowDefinitionOut)
async def activate_workflow_endpoint(
    workflow_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.workflows.activate"))
    ],
) -> WorkflowDefinitionOut:
    verify_csrf_if_cookie_auth(request)
    wf = await get_workflow_definition(db, workflow_id)
    if wf is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found")
    try:
        updated = await change_workflow_definition_status(
            db, wf=wf, target_status="ACTIVE", actor_user_id=current_user.id
        )
    except InvalidOrchestrationTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return WorkflowDefinitionOut.model_validate(updated)


@router.post("/workflows/{workflow_id}/pause", response_model=WorkflowDefinitionOut)
async def pause_workflow_endpoint(
    workflow_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.workflows.pause"))
    ],
) -> WorkflowDefinitionOut:
    verify_csrf_if_cookie_auth(request)
    wf = await get_workflow_definition(db, workflow_id)
    if wf is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found")
    try:
        updated = await change_workflow_definition_status(
            db, wf=wf, target_status="PAUSED", actor_user_id=current_user.id
        )
    except InvalidOrchestrationTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return WorkflowDefinitionOut.model_validate(updated)


@router.post("/workflows/{workflow_id}/archive", response_model=WorkflowDefinitionOut)
async def archive_workflow_endpoint(
    workflow_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.workflows.archive"))
    ],
) -> WorkflowDefinitionOut:
    verify_csrf_if_cookie_auth(request)
    wf = await get_workflow_definition(db, workflow_id)
    if wf is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found")
    try:
        updated = await change_workflow_definition_status(
            db, wf=wf, target_status="ARCHIVED", actor_user_id=current_user.id
        )
    except InvalidOrchestrationTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return WorkflowDefinitionOut.model_validate(updated)


# --- Workflow Executions ---


@router.post(
    "/workflows/{workflow_id}/execute",
    response_model=WorkflowExecuteResponse,
    status_code=status.HTTP_201_CREATED,
)
async def execute_workflow_endpoint(
    workflow_id: uuid.UUID,
    payload: ExecuteWorkflowRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.executions.start"))
    ],
) -> WorkflowExecuteResponse:
    verify_csrf_if_cookie_auth(request)
    _scope_company_if_present(current_user, payload.company_id)
    wf = await get_workflow_definition(db, workflow_id)
    if wf is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found")
    try:
        execution, replay = await start_workflow_execution(
            db,
            workflow_def=wf,
            company_id=payload.company_id,
            actor_user_id=current_user.id,
            trigger_type="MANUAL",
            input_data=payload.input_data,
            idempotency_key=payload.idempotency_key,
            run_immediately=payload.run_immediately,
        )
    except OrchestrationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return WorkflowExecuteResponse(
        execution=WorkflowExecutionOut.model_validate(execution),
        idempotent_replay=replay,
    )


@router.get("/executions", response_model=list[WorkflowExecutionOut])
async def list_executions_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.executions.read"))
    ],
    company_id: Annotated[uuid.UUID | None, Query()] = None,
    exec_status: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[WorkflowExecutionOut]:
    roles, _, accessible_ids = extract_user_rbac(current_user)
    is_global = current_user.is_superuser or any(
        r in roles for r in ("SUPER_ADMIN", "OPERATIONS_MANAGER", "JOB_MANAGER")
    )
    if company_id is not None:
        enforce_company_scope(current_user, company_id)

    stmt = (
        select(WorkflowExecution)
        .order_by(WorkflowExecution.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    if company_id is not None:
        stmt = stmt.where(WorkflowExecution.company_id == company_id)
    elif not is_global:
        stmt = stmt.where(WorkflowExecution.company_id.in_(accessible_ids))
    if exec_status:
        stmt = stmt.where(WorkflowExecution.status == exec_status)

    items = (await db.execute(stmt)).scalars().all()
    return [WorkflowExecutionOut.model_validate(i) for i in items]


@router.get("/executions/{execution_id}", response_model=WorkflowExecutionOut)
async def get_execution_endpoint(
    execution_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.executions.read"))
    ],
) -> WorkflowExecutionOut:
    exc = (
        await db.execute(
            select(WorkflowExecution).where(WorkflowExecution.id == execution_id)
        )
    ).scalar_one_or_none()
    if exc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Execution not found"
        )
    _scope_company_if_present(current_user, exc.company_id)
    return WorkflowExecutionOut.model_validate(exc)


@router.get(
    "/executions/{execution_id}/steps",
    response_model=list[WorkflowStepExecutionOut],
)
async def get_execution_steps_endpoint(
    execution_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.executions.read"))
    ],
) -> list[WorkflowStepExecutionOut]:
    exc = (
        await db.execute(
            select(WorkflowExecution).where(WorkflowExecution.id == execution_id)
        )
    ).scalar_one_or_none()
    if exc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Execution not found"
        )
    _scope_company_if_present(current_user, exc.company_id)
    steps = (
        await db.execute(
            select(WorkflowStepExecution)
            .where(WorkflowStepExecution.workflow_execution_id == execution_id)
            .order_by(WorkflowStepExecution.created_at.asc())
        )
    ).scalars().all()
    return [WorkflowStepExecutionOut.model_validate(s) for s in steps]


@router.post("/executions/{execution_id}/pause", response_model=WorkflowExecutionOut)
async def pause_execution_endpoint(
    execution_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.executions.cancel"))
    ],
) -> WorkflowExecutionOut:
    verify_csrf_if_cookie_auth(request)
    exc = (
        await db.execute(
            select(WorkflowExecution).where(WorkflowExecution.id == execution_id)
        )
    ).scalar_one_or_none()
    if exc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Execution not found")
    _scope_company_if_present(current_user, exc.company_id)
    try:
        exc.status = transition_execution_status(exc.status, "PAUSED")
    except InvalidOrchestrationTransitionError as err:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(err)) from err
    exc.paused_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(exc)
    return WorkflowExecutionOut.model_validate(exc)


@router.post("/executions/{execution_id}/resume", response_model=WorkflowExecutionOut)
async def resume_execution_endpoint(
    execution_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.executions.start"))
    ],
) -> WorkflowExecutionOut:
    verify_csrf_if_cookie_auth(request)
    exc = (
        await db.execute(
            select(WorkflowExecution).where(WorkflowExecution.id == execution_id)
        )
    ).scalar_one_or_none()
    if exc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Execution not found")
    _scope_company_if_present(current_user, exc.company_id)
    try:
        exc.status = transition_execution_status(exc.status, "RUNNING")
    except InvalidOrchestrationTransitionError as err:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(err)) from err
    exc.paused_at = None
    await db.commit()
    updated = await execute_workflow_steps(db, execution_id=exc.id)
    return WorkflowExecutionOut.model_validate(updated)


@router.post("/executions/{execution_id}/cancel", response_model=WorkflowExecutionOut)
async def cancel_execution_endpoint(
    execution_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.executions.cancel"))
    ],
) -> WorkflowExecutionOut:
    verify_csrf_if_cookie_auth(request)
    exc = (
        await db.execute(
            select(WorkflowExecution).where(WorkflowExecution.id == execution_id)
        )
    ).scalar_one_or_none()
    if exc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Execution not found")
    _scope_company_if_present(current_user, exc.company_id)
    try:
        exc.status = transition_execution_status(exc.status, "CANCELLED")
    except InvalidOrchestrationTransitionError as err:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(err)) from err
    exc.completed_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(exc)
    return WorkflowExecutionOut.model_validate(exc)


@router.post("/executions/{execution_id}/retry", response_model=WorkflowExecutionOut)
async def retry_execution_endpoint(
    execution_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.executions.retry"))
    ],
) -> WorkflowExecutionOut:
    verify_csrf_if_cookie_auth(request)
    exc = (
        await db.execute(
            select(WorkflowExecution).where(WorkflowExecution.id == execution_id)
        )
    ).scalar_one_or_none()
    if exc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Execution not found")
    _scope_company_if_present(current_user, exc.company_id)

    steps = (
        await db.execute(
            select(WorkflowStepExecution).where(
                WorkflowStepExecution.workflow_execution_id == exc.id,
                WorkflowStepExecution.status.in_(["FAILED", "RETRY_WAIT", "TIMED_OUT"]),
            )
        )
    ).scalars().all()
    for s in steps:
        s.status = transition_step_status(s.status, "READY")
        s.error_code = None
        s.error_message = None

    try:
        exc.status = transition_execution_status(exc.status, "RUNNING")
    except InvalidOrchestrationTransitionError as err:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(err)) from err
    await db.commit()
    updated = await execute_workflow_steps(db, execution_id=exc.id)
    return WorkflowExecutionOut.model_validate(updated)


# --- Workflow Approvals ---


@router.get("/approvals", response_model=list[WorkflowApprovalOut])
async def list_workflow_approvals_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_permissions("automation.approvals.read"))],
    approval_status: Annotated[str | None, Query(alias="status")] = None,
) -> list[WorkflowApprovalOut]:
    stmt = select(WorkflowApproval).order_by(WorkflowApproval.created_at.desc())
    if approval_status:
        stmt = stmt.where(WorkflowApproval.status == approval_status)
    items = (await db.execute(stmt)).scalars().all()
    return [WorkflowApprovalOut.model_validate(i) for i in items]


@router.get("/approvals/{approval_id}", response_model=WorkflowApprovalOut)
async def get_workflow_approval_endpoint(
    approval_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.approvals.read"))
    ],
) -> WorkflowApprovalOut:
    app = (
        await db.execute(
            select(WorkflowApproval).where(WorkflowApproval.id == approval_id)
        )
    ).scalar_one_or_none()
    if app is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found")
    _scope_company_if_present(current_user, app.company_id)
    return WorkflowApprovalOut.model_validate(app)


@router.post("/approvals/{approval_id}/approve", response_model=WorkflowApprovalOut)
async def approve_workflow_checkpoint_endpoint(
    approval_id: uuid.UUID,
    payload: WorkflowApprovalDecisionRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.approvals.decide"))
    ],
) -> WorkflowApprovalOut:
    verify_csrf_if_cookie_auth(request)
    app = (
        await db.execute(
            select(WorkflowApproval).where(WorkflowApproval.id == approval_id)
        )
    ).scalar_one_or_none()
    if app is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found")
    _scope_company_if_present(current_user, app.company_id)
    try:
        updated = await decide_workflow_approval(
            db,
            approval=app,
            decision="APPROVED",
            actor_user_id=current_user.id,
            comment=payload.comment,
        )
    except OrchestrationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return WorkflowApprovalOut.model_validate(updated)


@router.post("/approvals/{approval_id}/reject", response_model=WorkflowApprovalOut)
async def reject_workflow_checkpoint_endpoint(
    approval_id: uuid.UUID,
    payload: WorkflowApprovalDecisionRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.approvals.decide"))
    ],
) -> WorkflowApprovalOut:
    verify_csrf_if_cookie_auth(request)
    app = (
        await db.execute(
            select(WorkflowApproval).where(WorkflowApproval.id == approval_id)
        )
    ).scalar_one_or_none()
    if app is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found")
    _scope_company_if_present(current_user, app.company_id)
    try:
        updated = await decide_workflow_approval(
            db,
            approval=app,
            decision="REJECTED",
            actor_user_id=current_user.id,
            comment=payload.comment,
        )
    except OrchestrationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return WorkflowApprovalOut.model_validate(updated)


# --- Schedules ---


@router.post(
    "/schedules",
    response_model=WorkflowScheduleOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_schedule_endpoint(
    payload: CreateScheduleRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.schedules.manage"))
    ],
) -> WorkflowScheduleOut:
    verify_csrf_if_cookie_auth(request)
    _scope_company_if_present(current_user, payload.company_id)
    wf = await get_workflow_definition(db, payload.workflow_definition_id)
    if wf is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found")
    try:
        sched = await create_workflow_schedule(
            db,
            workflow_def=wf,
            company_id=payload.company_id,
            name=payload.name,
            schedule_type=payload.schedule_type,
            cron_expression=payload.cron_expression,
            interval_seconds=payload.interval_seconds,
            timezone_name=payload.timezone,
            input_data=payload.input_data,
            next_run_at=payload.next_run_at,
            actor_user_id=current_user.id,
        )
    except ScheduleError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    return WorkflowScheduleOut.model_validate(sched)


@router.get("/schedules", response_model=list[WorkflowScheduleOut])
async def list_schedules_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_permissions("automation.workflows.read"))],
) -> list[WorkflowScheduleOut]:
    items = (
        await db.execute(
            select(WorkflowSchedule).order_by(WorkflowSchedule.created_at.desc())
        )
    ).scalars().all()
    return [WorkflowScheduleOut.model_validate(i) for i in items]


@router.put("/schedules/{schedule_id}", response_model=WorkflowScheduleOut)
async def update_schedule_endpoint(
    schedule_id: uuid.UUID,
    payload: UpdateScheduleRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.schedules.manage"))
    ],
) -> WorkflowScheduleOut:
    verify_csrf_if_cookie_auth(request)
    sched = (
        await db.execute(
            select(WorkflowSchedule).where(WorkflowSchedule.id == schedule_id)
        )
    ).scalar_one_or_none()
    if sched is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found")
    _scope_company_if_present(current_user, sched.company_id)
    if payload.name is not None:
        sched.name = payload.name
    if payload.cron_expression is not None:
        sched.cron_expression = payload.cron_expression
    if payload.interval_seconds is not None:
        sched.interval_seconds = payload.interval_seconds
    if payload.timezone is not None:
        sched.timezone = payload.timezone
    if payload.input_data is not None:
        sched.input_data = payload.input_data
    try:
        validate_schedule_config(
            sched.schedule_type, sched.cron_expression, sched.interval_seconds
        )
    except ScheduleError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    await db.commit()
    await db.refresh(sched)
    return WorkflowScheduleOut.model_validate(sched)


@router.post("/schedules/{schedule_id}/pause", response_model=WorkflowScheduleOut)
async def pause_schedule_endpoint(
    schedule_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.schedules.manage"))
    ],
) -> WorkflowScheduleOut:
    verify_csrf_if_cookie_auth(request)
    sched = (
        await db.execute(
            select(WorkflowSchedule).where(WorkflowSchedule.id == schedule_id)
        )
    ).scalar_one_or_none()
    if sched is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found")
    _scope_company_if_present(current_user, sched.company_id)
    sched.status = "PAUSED"
    await db.commit()
    await db.refresh(sched)
    return WorkflowScheduleOut.model_validate(sched)


@router.post("/schedules/{schedule_id}/resume", response_model=WorkflowScheduleOut)
async def resume_schedule_endpoint(
    schedule_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.schedules.manage"))
    ],
) -> WorkflowScheduleOut:
    verify_csrf_if_cookie_auth(request)
    sched = (
        await db.execute(
            select(WorkflowSchedule).where(WorkflowSchedule.id == schedule_id)
        )
    ).scalar_one_or_none()
    if sched is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found")
    _scope_company_if_present(current_user, sched.company_id)
    sched.status = "ACTIVE"
    await db.commit()
    await db.refresh(sched)
    return WorkflowScheduleOut.model_validate(sched)


@router.delete("/schedules/{schedule_id}", response_model=WorkflowScheduleOut)
async def cancel_schedule_endpoint(
    schedule_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("automation.schedules.manage"))
    ],
) -> WorkflowScheduleOut:
    verify_csrf_if_cookie_auth(request)
    sched = (
        await db.execute(
            select(WorkflowSchedule).where(WorkflowSchedule.id == schedule_id)
        )
    ).scalar_one_or_none()
    if sched is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found")
    _scope_company_if_present(current_user, sched.company_id)
    sched.status = "CANCELLED"
    await db.commit()
    await db.refresh(sched)
    return WorkflowScheduleOut.model_validate(sched)


# --- Monitoring ---


@router.get("/monitoring/overview")
async def monitoring_overview_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_permissions("automation.monitoring.read"))],
    company_id: Annotated[uuid.UUID | None, Query()] = None,
) -> dict:
    return await get_monitoring_overview(db, company_id=company_id)


@router.get("/monitoring/failures", response_model=list[WorkflowExecutionOut])
async def monitoring_failures_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_permissions("automation.monitoring.read"))],
) -> list[WorkflowExecutionOut]:
    items = await list_failed_executions(db)
    return [WorkflowExecutionOut.model_validate(i) for i in items]


@router.get("/monitoring/events", response_model=list[WorkflowEventOut])
async def monitoring_events_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_permissions("automation.events.read"))],
) -> list[WorkflowEventOut]:
    items = await list_recent_events(db)
    return [WorkflowEventOut.model_validate(i) for i in items]


@router.get("/monitoring/health")
async def monitoring_health_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[User, Depends(require_permissions("automation.monitoring.read"))],
) -> dict:
    overview = await get_monitoring_overview(db)
    return {
        "status": "healthy",
        "pending_outbox_events": overview["pending_outbox_events"],
        "needs_reconciliation": overview["needs_reconciliation"],
    }
