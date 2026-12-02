"""Celery background tasks for the Automation Orchestration Engine."""

from __future__ import annotations

import asyncio
import uuid

from app.database.session import AsyncSessionLocal
from app.orchestration.engine.execution_engine import execute_workflow_steps
from app.orchestration.events.outbox_service import dispatch_pending_outbox_events
from app.orchestration.recovery.recovery_manager import recover_interrupted_workflows
from app.orchestration.scheduling.scheduler_service import dispatch_due_schedules
from app.workers.celery_app import celery_app


@celery_app.task(
    name="app.workers.orchestration_tasks.execute_workflow",
    bind=True,
    max_retries=2,
)
def execute_workflow(self, execution_id: str, worker_id: str = "celery-worker") -> dict:
    """Execute a workflow run on the orchestration queue."""
    try:
        async def _run() -> dict:
            async with AsyncSessionLocal() as db:
                exc = await execute_workflow_steps(
                    db, execution_id=uuid.UUID(execution_id), worker_id=worker_id
                )
                return {"execution_id": str(exc.id), "status": exc.status}

        return asyncio.run(_run())
    except Exception as exc:
        raise self.retry(exc=exc, countdown=10) from exc


@celery_app.task(name="app.workers.orchestration_tasks.dispatch_pending_events")
def dispatch_pending_events() -> dict:
    """Dispatch pending transactional outbox events."""
    async def _run() -> dict:
        async with AsyncSessionLocal() as db:
            count = await dispatch_pending_outbox_events(db)
            return {"dispatched_count": count}

    return asyncio.run(_run())


@celery_app.task(name="app.workers.orchestration_tasks.dispatch_due_schedules_task")
def dispatch_due_schedules_task() -> dict:
    """Trigger due scheduled workflows."""
    async def _run() -> dict:
        async with AsyncSessionLocal() as db:
            exec_ids = await dispatch_due_schedules(db)
            return {"triggered_count": len(exec_ids), "execution_ids": exec_ids}

    return asyncio.run(_run())


@celery_app.task(name="app.workers.orchestration_tasks.recover_stuck_executions")
def recover_stuck_executions() -> dict:
    """Recover expired leases, overdue approvals, due retries, and unknown outcomes."""
    async def _run() -> dict:
        async with AsyncSessionLocal() as db:
            return await recover_interrupted_workflows(db)

    return asyncio.run(_run())
