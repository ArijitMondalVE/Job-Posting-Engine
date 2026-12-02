"""Celery background tasks for AI job modification and remote eligibility."""

from __future__ import annotations

import asyncio
import uuid

from sqlalchemy import select

from app.database.session import AsyncSessionLocal
from app.models.job_generation import Job, JobGenerationVersion
from app.services.job_modification.proposal_service import create_modification_proposal
from app.services.job_modification.remote_eligibility_service import (
    evaluate_remote_eligibility,
)
from app.workers.celery_app import celery_app


async def _run_modification_async(
    job_id: str,
    actor_user_id: str,
    proposal_type: str,
    instructions: str | None,
    target_work_arrangement: str | None,
    idempotency_key: str,
) -> dict:
    async with AsyncSessionLocal() as db:
        job = (
            await db.execute(select(Job).where(Job.id == uuid.UUID(job_id)))
        ).scalar_one()
        proposal, replay = await create_modification_proposal(
            db,
            job=job,
            actor_user_id=uuid.UUID(actor_user_id),
            proposal_type=proposal_type,
            instructions=instructions,
            target_work_arrangement=target_work_arrangement,
            idempotency_key=idempotency_key,
        )
        return {
            "proposal_id": str(proposal.id),
            "status": proposal.status,
            "idempotent_replay": replay,
        }


async def _run_remote_eligibility_async(
    job_id: str,
    actor_user_id: str,
    target_work_arrangement: str,
) -> dict:
    async with AsyncSessionLocal() as db:
        job = (
            await db.execute(select(Job).where(Job.id == uuid.UUID(job_id)))
        ).scalar_one()
        version = (
            await db.execute(
                select(JobGenerationVersion).where(
                    JobGenerationVersion.job_id == job.id,
                    JobGenerationVersion.version_number == job.current_version_number,
                )
            )
        ).scalar_one()
        eval_res = await evaluate_remote_eligibility(
            db,
            job=job,
            version=version,
            target_work_arrangement=target_work_arrangement,
            actor_user_id=uuid.UUID(actor_user_id),
        )
        return {"evaluation_id": str(eval_res.id), "result": eval_res.result}


@celery_app.task(
    name="app.workers.job_modification_tasks.generate_modification_proposal",
    bind=True,
    max_retries=2,
)
def generate_modification_proposal(
    self,
    job_id: str,
    actor_user_id: str,
    proposal_type: str,
    idempotency_key: str,
    instructions: str | None = None,
    target_work_arrangement: str | None = None,
) -> dict:
    """Execute AI modification proposal generation on the job_modification queue."""
    try:
        return asyncio.run(
            _run_modification_async(
                job_id=job_id,
                actor_user_id=actor_user_id,
                proposal_type=proposal_type,
                instructions=instructions,
                target_work_arrangement=target_work_arrangement,
                idempotency_key=idempotency_key,
            )
        )
    except Exception as exc:
        raise self.retry(exc=exc, countdown=10) from exc


@celery_app.task(name="app.workers.job_modification_tasks.evaluate_remote_eligibility_task")
def evaluate_remote_eligibility_task(
    job_id: str,
    actor_user_id: str,
    target_work_arrangement: str,
) -> dict:
    """Evaluate remote/hybrid eligibility asynchronously."""
    return asyncio.run(
        _run_remote_eligibility_async(
            job_id=job_id,
            actor_user_id=actor_user_id,
            target_work_arrangement=target_work_arrangement,
        )
    )
