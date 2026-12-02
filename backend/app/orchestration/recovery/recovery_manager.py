"""Recovery manager for expired leases, stuck executions, and unknown external outcomes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.orchestration import (
    WorkflowApproval,
    WorkflowExecution,
    WorkflowStepExecution,
)
from app.orchestration.engine.execution_engine import execute_workflow_steps
from app.orchestration.engine.state_machine import (
    transition_execution_status,
    transition_step_status,
)
from app.orchestration.events.outbox_service import dispatch_pending_outbox_events
from app.services.publishing.reconciliation_service import (
    reconcile_unknown_publishing_requests,
)


async def recover_interrupted_workflows(db: AsyncSession) -> dict[str, Any]:
    """Detect expired worker leases, expired approvals, due retries, and unknown publishing states."""
    now = datetime.now(UTC)
    recovered_leases = 0
    expired_approvals = 0
    retried_steps = 0

    # 1. Recover expired worker leases on RUNNING executions
    stuck_execs = (
        await db.execute(
            select(WorkflowExecution).where(
                WorkflowExecution.status == "RUNNING",
                WorkflowExecution.worker_lease_expires_at.is_not(None),
                WorkflowExecution.worker_lease_expires_at < now,
            )
        )
    ).scalars().all()
    for exc in stuck_execs:
        exc.worker_lease_owner = None
        exc.worker_lease_expires_at = None
        await db.commit()
        await execute_workflow_steps(db, execution_id=exc.id, worker_id="recovery-worker")
        recovered_leases += 1

    # 2. Expire overdue PENDING workflow approvals
    overdue_approvals = (
        await db.execute(
            select(WorkflowApproval).where(
                WorkflowApproval.status == "PENDING",
                WorkflowApproval.expires_at.is_not(None),
                WorkflowApproval.expires_at < now,
            )
        )
    ).scalars().all()
    for app in overdue_approvals:
        app.status = "EXPIRED"
        expired_approvals += 1
    if overdue_approvals:
        await db.commit()

    # 3. Resume steps whose retry timer is due
    due_retries = (
        await db.execute(
            select(WorkflowStepExecution).where(
                WorkflowStepExecution.status == "RETRY_WAIT",
                WorkflowStepExecution.next_retry_at.is_not(None),
                WorkflowStepExecution.next_retry_at <= now,
            )
        )
    ).scalars().all()
    for sexec in due_retries:
        sexec.status = transition_step_status(sexec.status, "READY")
        sexec.next_retry_at = None
        exc = (
            await db.execute(
                select(WorkflowExecution).where(
                    WorkflowExecution.id == sexec.workflow_execution_id
                )
            )
        ).scalar_one()
        if exc.status == "RETRY_WAIT":
            exc.status = transition_execution_status(exc.status, "RUNNING")
        await db.commit()
        await execute_workflow_steps(db, execution_id=exc.id, worker_id="retry-worker")
        retried_steps += 1

    # 4. Delegate ambiguous publishing states to Phase 8 reconciliation
    reconciled_pub = await reconcile_unknown_publishing_requests(db)

    # 5. Dispatch pending outbox events
    dispatched_events = await dispatch_pending_outbox_events(db)

    return {
        "recovered_leases": recovered_leases,
        "expired_approvals": expired_approvals,
        "retried_steps": retried_steps,
        "reconciled_publishing_requests": len(reconciled_pub),
        "dispatched_outbox_events": dispatched_events,
    }
