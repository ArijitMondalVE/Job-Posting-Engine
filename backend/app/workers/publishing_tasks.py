"""Celery background tasks for controlled job publishing and reconciliation."""

from __future__ import annotations

import asyncio
import uuid

from sqlalchemy import select

from app.database.session import AsyncSessionLocal
from app.models.job_generation import Job
from app.services.publishing.publishing_service import (
    create_and_execute_publishing_request,
    expire_published_job,
)
from app.services.publishing.reconciliation_service import (
    reconcile_unknown_publishing_requests,
)
from app.workers.celery_app import celery_app


async def _run_publish_job_async(
    job_id: str,
    actor_user_id: str,
    version_number: int | None,
    operation: str,
    idempotency_key: str,
    provider_override: str | None,
) -> dict:
    async with AsyncSessionLocal() as db:
        job = (
            await db.execute(select(Job).where(Job.id == uuid.UUID(job_id)))
        ).scalar_one()
        pub_req, replay = await create_and_execute_publishing_request(
            db,
            job=job,
            actor_user_id=uuid.UUID(actor_user_id),
            version_number=version_number,
            operation=operation,
            confirmed_by_user=True,
            idempotency_key=idempotency_key,
            provider_override=provider_override,
        )
        return {
            "publishing_request_id": str(pub_req.id),
            "request_status": pub_req.request_status,
            "idempotent_replay": replay,
        }


async def _run_reconcile_async() -> dict:
    async with AsyncSessionLocal() as db:
        reconciled_ids = await reconcile_unknown_publishing_requests(db)
        return {"reconciled_count": len(reconciled_ids), "ids": reconciled_ids}


async def _run_expire_async(
    job_id: str, actor_user_id: str, reason: str | None, provider_override: str | None
) -> dict:
    async with AsyncSessionLocal() as db:
        job = (
            await db.execute(select(Job).where(Job.id == uuid.UUID(job_id)))
        ).scalar_one()
        pub_req = await expire_published_job(
            db,
            job=job,
            actor_user_id=uuid.UUID(actor_user_id),
            reason=reason,
            provider_override=provider_override,
        )
        return {
            "publishing_request_id": str(pub_req.id),
            "request_status": pub_req.request_status,
        }


@celery_app.task(
    name="app.workers.publishing_tasks.execute_publishing_task",
    bind=True,
    max_retries=2,
)
def execute_publishing_task(
    self,
    job_id: str,
    actor_user_id: str,
    idempotency_key: str,
    version_number: int | None = None,
    operation: str = "PUBLISH",
    provider_override: str | None = None,
) -> dict:
    """Execute an idempotent job publishing request on the job_publishing queue."""
    try:
        return asyncio.run(
            _run_publish_job_async(
                job_id=job_id,
                actor_user_id=actor_user_id,
                version_number=version_number,
                operation=operation,
                idempotency_key=idempotency_key,
                provider_override=provider_override,
            )
        )
    except Exception as exc:
        raise self.retry(exc=exc, countdown=10) from exc


@celery_app.task(name="app.workers.publishing_tasks.reconcile_publishing_task")
def reconcile_publishing_task() -> dict:
    """Reconcile all publishing requests in PUBLISH_STATUS_UNKNOWN."""
    return asyncio.run(_run_reconcile_async())


@celery_app.task(name="app.workers.publishing_tasks.expire_job_task")
def expire_job_task(
    job_id: str,
    actor_user_id: str,
    reason: str | None = None,
    provider_override: str | None = None,
) -> dict:
    """Expire a published job on the job_publishing queue."""
    return asyncio.run(
        _run_expire_async(
            job_id=job_id,
            actor_user_id=actor_user_id,
            reason=reason,
            provider_override=provider_override,
        )
    )
