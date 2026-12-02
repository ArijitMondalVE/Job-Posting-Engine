"""Core workflow execution engine with DB leases, dependency resolution, and approval gates."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.models.company import Company
from app.models.orchestration import (
    WorkflowApproval,
    WorkflowDefinition,
    WorkflowExecution,
    WorkflowExecutionLog,
    WorkflowStepDefinition,
    WorkflowStepExecution,
)
from app.orchestration.engine.dependency_resolver import (
    evaluate_restricted_condition,
    get_ready_step_keys,
)
from app.orchestration.engine.retry_manager import (
    classify_step_error,
    compute_next_retry_at,
)
from app.orchestration.engine.state_machine import (
    transition_execution_status,
    transition_step_status,
)
from app.orchestration.events.outbox_service import record_outbox_event
from app.orchestration.executors.handler_registry import (
    HANDLER_REGISTRY,
    SENSITIVE_HANDLERS,
    StepExecutionError,
    revalidate_company_authorization,
)
from app.services.audit_service import record_audit_event


class OrchestrationError(ValueError):
    """Domain error for workflow execution operations."""

    def __init__(self, message: str, *, status_code: int = 409) -> None:
        super().__init__(message)
        self.status_code = status_code


async def _append_log(
    db: AsyncSession,
    execution_id: uuid.UUID,
    message: str,
    *,
    step_key: str | None = None,
    level: str = "INFO",
    metadata: dict[str, Any] | None = None,
) -> None:
    db.add(
        WorkflowExecutionLog(
            workflow_execution_id=execution_id,
            step_key=step_key,
            level=level,
            message=message,
            log_metadata=metadata or {},
        )
    )


async def start_workflow_execution(
    db: AsyncSession,
    *,
    workflow_def: WorkflowDefinition,
    company_id: uuid.UUID | None,
    actor_user_id: uuid.UUID | None,
    trigger_type: str = "MANUAL",
    trigger_reference: str | None = None,
    input_data: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    run_immediately: bool = True,
) -> tuple[WorkflowExecution, bool]:
    """Start a workflow execution with idempotency, company safety checks, and concurrency limits."""
    settings = get_settings()
    if not settings.AUTOMATION_ENABLED:
        raise OrchestrationError("Automation engine is disabled.", status_code=503)

    if workflow_def.status != "ACTIVE":
        raise OrchestrationError(
            f"Workflow definition must be ACTIVE to execute (current: {workflow_def.status}).",
            status_code=409,
        )

    resolved_key = idempotency_key or f"exec-{workflow_def.id}-{uuid.uuid4().hex[:12]}"
    existing = (
        await db.execute(
            select(WorkflowExecution).where(
                WorkflowExecution.idempotency_key == resolved_key
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing, True

    if company_id is not None:
        company = (
            await db.execute(select(Company).where(Company.id == company_id))
        ).scalar_one_or_none()
        if company is None:
            raise OrchestrationError("Company not found.", status_code=404)
        if company.lifecycle_status in {"SUSPENDED", "OPTED_OUT"}:
            raise OrchestrationError(
                f"Company lifecycle '{company.lifecycle_status}' prevents starting workflows.",
                status_code=403,
            )

        active_count = (
            await db.execute(
                select(func.count(WorkflowExecution.id)).where(
                    WorkflowExecution.company_id == company_id,
                    WorkflowExecution.status.in_(
                        ["PENDING", "QUEUED", "RUNNING", "WAITING_FOR_APPROVAL"]
                    ),
                )
            )
        ).scalar_one()
        if active_count >= settings.AUTOMATION_MAX_CONCURRENT_WORKFLOWS:
            raise OrchestrationError(
                "Maximum concurrent workflows reached for this company.",
                status_code=429,
            )

    corr_id = f"corr-{uuid.uuid4().hex[:16]}"
    execution = WorkflowExecution(
        workflow_definition_id=workflow_def.id,
        workflow_definition_version=workflow_def.version,
        company_id=company_id,
        triggered_by=actor_user_id,
        trigger_type=trigger_type,
        trigger_reference=trigger_reference,
        status="PENDING",
        input_data=input_data or {},
        context_data=dict(input_data or {}),
        result_data={},
        correlation_id=corr_id,
        idempotency_key=resolved_key,
    )
    db.add(execution)
    await db.flush()

    for sdef in sorted(workflow_def.steps, key=lambda s: s.execution_order):
        max_att = int(
            (sdef.retry_policy or {}).get(
                "max_attempts", settings.AUTOMATION_DEFAULT_MAX_RETRIES
            )
        )
        db.add(
            WorkflowStepExecution(
                workflow_execution_id=execution.id,
                step_definition_id=sdef.id,
                step_key=sdef.step_key,
                handler_type=sdef.handler_type,
                status="PENDING",
                input_data=sdef.configuration or {},
                max_attempts=max(1, max_att),
            )
        )

    await _append_log(
        db,
        execution.id,
        f"Workflow execution created (version={workflow_def.version}, trigger={trigger_type}).",
    )
    await record_outbox_event(
        db,
        event_type="WORKFLOW_EXECUTION_CREATED",
        aggregate_type="workflow_execution",
        aggregate_id=str(execution.id),
        company_id=company_id,
        payload={"workflow_definition_id": str(workflow_def.id)},
        correlation_id=corr_id,
        idempotency_key=f"outbox-exec-created-{execution.id}",
    )
    await record_audit_event(
        db,
        action="automation.execution.started",
        resource_type="workflow_execution",
        actor_user_id=actor_user_id,
        resource_id=str(execution.id),
        metadata={"company_id": str(company_id) if company_id else None},
    )
    await db.commit()

    if run_immediately:
        execution = await execute_workflow_steps(db, execution_id=execution.id)

    await db.refresh(execution)
    return execution, False


async def acquire_execution_lease(
    db: AsyncSession, *, execution: WorkflowExecution, worker_id: str
) -> bool:
    """Acquire DB-backed worker lease if unclaimed or expired."""
    now = datetime.now(UTC)
    if (
        execution.worker_lease_owner
        and execution.worker_lease_owner != worker_id
        and execution.worker_lease_expires_at
        and execution.worker_lease_expires_at > now
    ):
        return False

    lease_seconds = get_settings().AUTOMATION_WORKER_LEASE_SECONDS
    execution.worker_lease_owner = worker_id
    execution.worker_lease_expires_at = now + timedelta(seconds=lease_seconds)
    await db.commit()
    return True


async def execute_workflow_steps(
    db: AsyncSession,
    *,
    execution_id: uuid.UUID,
    worker_id: str = "inline-worker",
) -> WorkflowExecution:
    """Execute dependency-ready steps sequentially until completion, approval wait, or failure."""
    execution = (
        await db.execute(
            select(WorkflowExecution)
            .options(selectinload(WorkflowExecution.step_executions))
            .where(WorkflowExecution.id == execution_id)
        )
    ).scalar_one()

    if execution.status in {"COMPLETED", "COMPLETED_WITH_WARNINGS", "CANCELLED", "PAUSED"}:
        return execution

    claimed = await acquire_execution_lease(db, execution=execution, worker_id=worker_id)
    if not claimed:
        return execution

    wf_def = (
        await db.execute(
            select(WorkflowDefinition)
            .options(selectinload(WorkflowDefinition.steps))
            .where(WorkflowDefinition.id == execution.workflow_definition_id)
        )
    ).scalar_one()

    if execution.status in {"PENDING", "QUEUED", "RETRY_WAIT"}:
        execution.status = transition_execution_status(execution.status, "RUNNING")
        if execution.started_at is None:
            execution.started_at = datetime.now(UTC)
        await db.commit()

    step_defs_by_key: dict[str, WorkflowStepDefinition] = {
        s.step_key: s for s in wf_def.steps
    }

    while True:
        await db.refresh(execution)
        if execution.status in {"PAUSED", "CANCELLED", "WAITING_FOR_APPROVAL"}:
            break

        step_execs = (
            await db.execute(
                select(WorkflowStepExecution).where(
                    WorkflowStepExecution.workflow_execution_id == execution.id
                )
            )
        ).scalars().all()
        step_execs_by_key = {s.step_key: s for s in step_execs}

        ready_keys = get_ready_step_keys(wf_def.steps, step_execs_by_key)
        if not ready_keys:
            # Check terminal states
            statuses = {s.status for s in step_execs}
            if "WAITING_FOR_APPROVAL" in statuses:
                execution.status = transition_execution_status(
                    execution.status, "WAITING_FOR_APPROVAL"
                )
            elif "UNKNOWN" in statuses:
                execution.status = transition_execution_status(
                    execution.status, "NEEDS_RECONCILIATION"
                )
            elif "RETRY_WAIT" in statuses:
                execution.status = transition_execution_status(
                    execution.status, "RETRY_WAIT"
                )
            elif "FAILED" in statuses or "TIMED_OUT" in statuses:
                execution.status = transition_execution_status(
                    execution.status, "FAILED"
                )
                execution.completed_at = datetime.now(UTC)
            elif statuses.issubset({"SUCCEEDED", "SKIPPED"}):
                execution.status = transition_execution_status(
                    execution.status, "COMPLETED"
                )
                execution.completed_at = datetime.now(UTC)
                await record_outbox_event(
                    db,
                    event_type="WORKFLOW_EXECUTION_COMPLETED",
                    aggregate_type="workflow_execution",
                    aggregate_id=str(execution.id),
                    company_id=execution.company_id,
                    payload={"result": execution.result_data},
                    correlation_id=execution.correlation_id,
                    idempotency_key=f"outbox-exec-done-{execution.id}",
                )
            execution.worker_lease_owner = None
            execution.worker_lease_expires_at = None
            await db.commit()
            break

        step_key = ready_keys[0]
        sdef = step_defs_by_key[step_key]
        sexec = step_execs_by_key[step_key]
        execution.current_step_key = step_key

        # Restricted conditional check
        condition = (sdef.configuration or {}).get("condition")
        if not evaluate_restricted_condition(condition, execution.context_data or {}):
            sexec.status = transition_step_status(sexec.status, "SKIPPED")
            sexec.completed_at = datetime.now(UTC)
            await _append_log(db, execution.id, "Step skipped by condition.", step_key=step_key)
            await db.commit()
            continue

        # Human approval checkpoint
        if sdef.requires_human_approval:
            sexec.status = transition_step_status(sexec.status, "WAITING_FOR_APPROVAL")
            sexec.started_at = sexec.started_at or datetime.now(UTC)
            execution.status = transition_execution_status(
                execution.status, "WAITING_FOR_APPROVAL"
            )
            db.add(
                WorkflowApproval(
                    workflow_execution_id=execution.id,
                    workflow_step_execution_id=sexec.id,
                    company_id=execution.company_id,
                    approval_type=str(
                        (sdef.configuration or {}).get(
                            "approval_type", "MANUAL_EXCEPTION_REVIEW"
                        )
                    ),
                    requested_by=execution.triggered_by,
                    status="PENDING",
                    approval_context={
                        "step_key": step_key,
                        "step_name": sdef.name,
                        "input_data": execution.input_data,
                    },
                )
            )
            await _append_log(
                db,
                execution.id,
                f"Paused at human approval checkpoint '{step_key}'.",
                step_key=step_key,
            )
            execution.worker_lease_owner = None
            execution.worker_lease_expires_at = None
            await db.commit()
            break

        # Execute registered handler
        sexec.status = transition_step_status(sexec.status, "RUNNING")
        sexec.attempt_count += 1
        sexec.started_at = sexec.started_at or datetime.now(UTC)
        await db.commit()

        try:
            if sdef.handler_type in SENSITIVE_HANDLERS:
                await revalidate_company_authorization(db, execution.company_id)

            handler = HANDLER_REGISTRY[sdef.handler_type]
            step_ctx = dict(execution.context_data or {})
            step_ctx["step_idempotency_key"] = (
                f"{execution.idempotency_key}:{step_key}:{sexec.attempt_count}"
            )
            output = await handler(
                db,
                execution.company_id,
                execution.triggered_by,
                sdef.configuration or {},
                step_ctx,
            )
            sexec.status = transition_step_status(sexec.status, "SUCCEEDED")
            sexec.output_data = output
            sexec.completed_at = datetime.now(UTC)
            merged_ctx = dict(execution.context_data or {})
            merged_ctx.update(output)
            execution.context_data = merged_ctx
            merged_res = dict(execution.result_data or {})
            merged_res[step_key] = output
            execution.result_data = merged_res
            await _append_log(
                db, execution.id, f"Step '{step_key}' succeeded.", step_key=step_key
            )
            await db.commit()
        except StepExecutionError as exc:
            classification = classify_step_error(exc.error_code, sdef.retry_policy)
            sexec.error_code = exc.error_code
            sexec.error_message = str(exc)
            if classification == "AMBIGUOUS":
                sexec.status = transition_step_status(sexec.status, "UNKNOWN")
                execution.status = transition_execution_status(
                    execution.status, "NEEDS_RECONCILIATION"
                )
                await _append_log(
                    db,
                    execution.id,
                    f"Step '{step_key}' outcome unknown; reconciliation required.",
                    step_key=step_key,
                    level="WARNING",
                )
                await db.commit()
                break
            if (
                classification == "RETRYABLE"
                and sexec.attempt_count < sexec.max_attempts
            ):
                sexec.status = transition_step_status(sexec.status, "RETRY_WAIT")
                sexec.next_retry_at = compute_next_retry_at(
                    sexec.attempt_count, sdef.retry_policy
                )
                execution.status = transition_execution_status(
                    execution.status, "RETRY_WAIT"
                )
                await _append_log(
                    db,
                    execution.id,
                    f"Step '{step_key}' scheduled for retry ({exc.error_code}).",
                    step_key=step_key,
                    level="WARNING",
                )
                await db.commit()
                break

            sexec.status = transition_step_status(sexec.status, "FAILED")
            sexec.completed_at = datetime.now(UTC)
            execution.status = transition_execution_status(execution.status, "FAILED")
            execution.completed_at = datetime.now(UTC)
            await _append_log(
                db,
                execution.id,
                f"Step '{step_key}' failed permanently: {exc}",
                step_key=step_key,
                level="ERROR",
            )
            await db.commit()
            break

    await db.refresh(execution)
    return execution


async def decide_workflow_approval(
    db: AsyncSession,
    *,
    approval: WorkflowApproval,
    decision: str,  # APPROVED | REJECTED
    actor_user_id: uuid.UUID,
    comment: str | None = None,
) -> WorkflowApproval:
    """Approve or reject a WorkflowApproval checkpoint with separation of duties."""
    if approval.status != "PENDING":
        raise OrchestrationError(
            f"Workflow approval is already '{approval.status}'.", status_code=409
        )
    if approval.expires_at and approval.expires_at < datetime.now(UTC):
        approval.status = "EXPIRED"
        await db.commit()
        raise OrchestrationError("Workflow approval has expired.", status_code=409)
    if decision == "APPROVED" and approval.requested_by == actor_user_id:
        raise OrchestrationError(
            "Separation of duties: requester cannot approve their own workflow checkpoint.",
            status_code=403,
        )

    approval.status = decision
    approval.decided_by = actor_user_id
    approval.decided_at = datetime.now(UTC)
    approval.comment = comment

    step_exec = (
        await db.execute(
            select(WorkflowStepExecution).where(
                WorkflowStepExecution.id == approval.workflow_step_execution_id
            )
        )
    ).scalar_one()
    execution = (
        await db.execute(
            select(WorkflowExecution).where(
                WorkflowExecution.id == approval.workflow_execution_id
            )
        )
    ).scalar_one()

    if decision == "APPROVED":
        step_exec.status = transition_step_status(step_exec.status, "SUCCEEDED")
        step_exec.output_data = {"approved_by": str(actor_user_id), "comment": comment}
        step_exec.completed_at = datetime.now(UTC)
        execution.status = transition_execution_status(execution.status, "RUNNING")
        await db.commit()
        await execute_workflow_steps(db, execution_id=execution.id)
    else:
        step_exec.status = transition_step_status(step_exec.status, "FAILED")
        step_exec.error_code = "approval_rejected"
        step_exec.error_message = comment or "Rejected by reviewer"
        step_exec.completed_at = datetime.now(UTC)
        execution.status = transition_execution_status(execution.status, "FAILED")
        execution.completed_at = datetime.now(UTC)
        await db.commit()

    await db.refresh(approval)
    return approval
