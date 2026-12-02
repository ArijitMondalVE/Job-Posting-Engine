"""Database-backed workflow scheduler with cron validation and duplicate prevention."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.orchestration import WorkflowDefinition, WorkflowSchedule
from app.orchestration.engine.execution_engine import start_workflow_execution

_CRON_RE = re.compile(
    r"^(\*|\*/\d+|\d+(,\d+)*)\s+(\*|\*/\d+|\d+(,\d+)*)\s+(\*|\*/\d+|\d+(,\d+)*)\s+(\*|\*/\d+|\d+(,\d+)*)\s+(\*|\*/\d+|\d+(,\d+)*)$"
)


class ScheduleError(ValueError):
    """Raised when a workflow schedule configuration is invalid."""


def validate_schedule_config(
    schedule_type: str, cron_expression: str | None, interval_seconds: int | None
) -> None:
    if schedule_type == "RECURRING":
        if cron_expression:
            if not _CRON_RE.match(cron_expression.strip()):
                raise ScheduleError("Invalid 5-field cron expression.")
        elif interval_seconds is None or interval_seconds < 60:
            raise ScheduleError(
                "Recurring schedules require a valid cron_expression or interval_seconds >= 60."
            )
    elif schedule_type not in {"ONE_TIME", "EVENT"}:
        raise ScheduleError(f"Unsupported schedule_type: {schedule_type}")


async def create_workflow_schedule(
    db: AsyncSession,
    *,
    workflow_def: WorkflowDefinition,
    company_id: uuid.UUID | None,
    name: str,
    schedule_type: str,
    cron_expression: str | None,
    interval_seconds: int | None,
    timezone_name: str,
    input_data: dict[str, Any],
    next_run_at: datetime | None,
    actor_user_id: uuid.UUID,
) -> WorkflowSchedule:
    validate_schedule_config(schedule_type, cron_expression, interval_seconds)
    computed_next = next_run_at or (
        datetime.now(UTC) + timedelta(seconds=interval_seconds or 3600)
    )
    sched = WorkflowSchedule(
        workflow_definition_id=workflow_def.id,
        company_id=company_id,
        name=name,
        schedule_type=schedule_type,
        cron_expression=cron_expression,
        interval_seconds=interval_seconds,
        timezone=timezone_name,
        status="ACTIVE",
        input_data=input_data,
        next_run_at=computed_next,
        created_by=actor_user_id,
    )
    db.add(sched)
    await db.commit()
    await db.refresh(sched)
    return sched


async def dispatch_due_schedules(db: AsyncSession) -> list[str]:
    """Dispatch ACTIVE schedules whose next_run_at <= now without duplicate runs."""
    now = datetime.now(UTC)
    due = (
        await db.execute(
            select(WorkflowSchedule).where(
                WorkflowSchedule.status == "ACTIVE",
                WorkflowSchedule.next_run_at.is_not(None),
                WorkflowSchedule.next_run_at <= now,
            )
        )
    ).scalars().all()

    triggered_exec_ids: list[str] = []
    for sched in due:
        wf_def = (
            await db.execute(
                select(WorkflowDefinition)
                .options(selectinload(WorkflowDefinition.steps))
                .where(WorkflowDefinition.id == sched.workflow_definition_id)
            )
        ).scalar_one_or_none()
        if wf_def is None or wf_def.status != "ACTIVE":
            continue

        occurrence_key = (
            f"sched-{sched.id}-{sched.next_run_at.isoformat() if sched.next_run_at else now.isoformat()}"
        )
        execution, _ = await start_workflow_execution(
            db,
            workflow_def=wf_def,
            company_id=sched.company_id,
            actor_user_id=sched.created_by,
            trigger_type="SCHEDULED",
            trigger_reference=str(sched.id),
            input_data=sched.input_data,
            idempotency_key=occurrence_key,
            run_immediately=True,
        )
        triggered_exec_ids.append(str(execution.id))
        sched.last_run_at = now
        if sched.schedule_type == "ONE_TIME":
            sched.status = "COMPLETED"
            sched.next_run_at = None
        else:
            sched.next_run_at = now + timedelta(seconds=sched.interval_seconds or 3600)
        await db.commit()

    return triggered_exec_ids
