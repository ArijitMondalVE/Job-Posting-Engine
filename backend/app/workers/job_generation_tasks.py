"""Celery background tasks for asynchronous AI job generation."""

from __future__ import annotations

import asyncio
import uuid

from app.database.session import AsyncSessionLocal
from app.services.job_generation.generation_service import generate_job_draft
from app.workers.celery_app import celery_app


async def _run_generate_job_async(
    company_id: str,
    payload: dict,
    actor_user_id: str,
    idempotency_key: str | None = None,
    provider_override: str | None = None,
) -> dict:
    async with AsyncSessionLocal() as db:
        result = await generate_job_draft(
            db,
            company_id=uuid.UUID(company_id),
            payload=payload,
            actor_user_id=uuid.UUID(actor_user_id),
            idempotency_key=idempotency_key,
            provider_override=provider_override,
        )
        return {
            "job_id": str(result["job"].id),
            "generation_request_id": str(result["generation_request"].id),
            "version_number": result["version"].version_number,
            "quality_score": result["quality_evaluation"].overall_score,
            "status": result["job"].status,
        }


@celery_app.task(
    name="app.workers.job_generation_tasks.generate_job_task",
    bind=True,
    max_retries=2,
)
def generate_job_task(
    self,
    company_id: str,
    payload: dict,
    actor_user_id: str,
    idempotency_key: str | None = None,
    provider_override: str | None = None,
) -> dict:
    """Execute AI job generation asynchronously on the job_generation queue."""
    try:
        return asyncio.run(
            _run_generate_job_async(
                company_id=company_id,
                payload=payload,
                actor_user_id=actor_user_id,
                idempotency_key=idempotency_key,
                provider_override=provider_override,
            )
        )
    except Exception as exc:
        raise self.retry(exc=exc, countdown=10) from exc
