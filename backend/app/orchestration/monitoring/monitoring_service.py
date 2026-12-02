"""Monitoring and observability metrics for the Automation Orchestration Engine."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.orchestration import (
    OutboxEvent,
    WorkflowApproval,
    WorkflowDefinition,
    WorkflowEvent,
    WorkflowExecution,
    WorkflowSchedule,
)


async def get_monitoring_overview(
    db: AsyncSession, *, company_id: uuid.UUID | None = None
) -> dict[str, Any]:
    wf_total = (await db.execute(select(func.count(WorkflowDefinition.id)))).scalar_one()
    wf_active = (
        await db.execute(
            select(func.count(WorkflowDefinition.id)).where(
                WorkflowDefinition.status == "ACTIVE"
            )
        )
    ).scalar_one()

    exec_stmt = select(WorkflowExecution.status, func.count(WorkflowExecution.id)).group_by(
        WorkflowExecution.status
    )
    if company_id is not None:
        exec_stmt = exec_stmt.where(WorkflowExecution.company_id == company_id)
    counts_by_status = {
        row[0]: int(row[1]) for row in (await db.execute(exec_stmt)).all()
    }

    pending_approvals = (
        await db.execute(
            select(func.count(WorkflowApproval.id)).where(
                WorkflowApproval.status == "PENDING"
            )
        )
    ).scalar_one()
    active_schedules = (
        await db.execute(
            select(func.count(WorkflowSchedule.id)).where(
                WorkflowSchedule.status == "ACTIVE"
            )
        )
    ).scalar_one()
    pending_outbox = (
        await db.execute(
            select(func.count(OutboxEvent.id)).where(OutboxEvent.status == "PENDING")
        )
    ).scalar_one()

    return {
        "total_workflows": int(wf_total),
        "active_workflows": int(wf_active),
        "running_executions": counts_by_status.get("RUNNING", 0),
        "waiting_for_approval": counts_by_status.get("WAITING_FOR_APPROVAL", 0),
        "completed_executions": counts_by_status.get("COMPLETED", 0),
        "failed_executions": counts_by_status.get("FAILED", 0),
        "needs_reconciliation": counts_by_status.get("NEEDS_RECONCILIATION", 0),
        "pending_approvals": int(pending_approvals),
        "active_schedules": int(active_schedules),
        "pending_outbox_events": int(pending_outbox),
        "executions_by_status": counts_by_status,
    }


async def list_failed_executions(
    db: AsyncSession, *, limit: int = 20
) -> list[WorkflowExecution]:
    stmt = (
        select(WorkflowExecution)
        .where(
            WorkflowExecution.status.in_(
                ["FAILED", "TIMED_OUT", "NEEDS_RECONCILIATION"]
            )
        )
        .order_by(WorkflowExecution.updated_at.desc())
        .limit(limit)
    )
    return list((await db.execute(stmt)).scalars().all())


async def list_recent_events(
    db: AsyncSession, *, limit: int = 50
) -> list[WorkflowEvent]:
    stmt = (
        select(WorkflowEvent)
        .order_by(WorkflowEvent.occurred_at.desc())
        .limit(limit)
    )
    return list((await db.execute(stmt)).scalars().all())
