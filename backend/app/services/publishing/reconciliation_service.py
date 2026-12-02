"""Reconciliation service for uncertain/unknown publishing outcomes."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.publishing.base import PublishingProvider
from app.integrations.publishing.factory import get_publishing_provider
from app.models.indeed import IndeedJobMapping
from app.models.job_generation import Job
from app.models.publishing import JobPublishingEvent, JobPublishingRequest
from app.services.audit_service import record_audit_event
from app.services.publishing.lifecycle_service import transition_job_status


async def reconcile_publishing_request(
    db: AsyncSession,
    *,
    publishing_request: JobPublishingRequest,
    actor_user_id: uuid.UUID | None = None,
    provider_instance: PublishingProvider | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> JobPublishingRequest:
    """Reconcile an uncertain publishing request by querying provider state safely."""
    if publishing_request.request_status not in {
        "PUBLISH_STATUS_UNKNOWN",
        "PUBLISHING",
        "PUBLISH_REQUESTED",
    }:
        return publishing_request

    provider = provider_instance or get_publishing_provider(publishing_request.provider)
    result = await provider.reconcile_request(
        sourced_posting_id=publishing_request.sourced_posting_id
        or f"ajpe-job-{publishing_request.job_id}",
        idempotency_key=publishing_request.idempotency_key,
        operation=publishing_request.operation,
    )

    job = (
        await db.execute(select(Job).where(Job.id == publishing_request.job_id))
    ).scalar_one()
    job_mapping = (
        await db.execute(
            select(IndeedJobMapping).where(IndeedJobMapping.internal_job_id == job.id)
        )
    ).scalar_one_or_none()

    now = datetime.now(UTC)
    if result.status in {"PUBLISHED", "UPDATED"}:
        publishing_request.request_status = "PUBLISHED"
        publishing_request.provider_reference = result.provider_reference
        publishing_request.error_code = None
        publishing_request.error_message_safe = None
        publishing_request.completed_at = now
        job.status = transition_job_status(job.status, "PUBLISHED")
        if job_mapping is not None:
            job_mapping.indeed_job_posting_id = result.provider_reference
            job_mapping.job_sync_status = "MOCK_PUBLISHED" if result.is_mock else "PUBLISHED"
            job_mapping.last_verified_at = now
    elif result.status == "FAILED":
        publishing_request.request_status = "PUBLISH_FAILED"
        publishing_request.error_code = result.error_code
        publishing_request.error_message_safe = result.error_message_safe
        publishing_request.completed_at = now
        job.status = transition_job_status(job.status, "PUBLISH_FAILED")
    else:
        publishing_request.request_status = "PUBLISH_STATUS_UNKNOWN"

    db.add(
        JobPublishingEvent(
            publishing_request_id=publishing_request.id,
            job_id=publishing_request.job_id,
            company_id=publishing_request.company_id,
            event_type="RECONCILIATION_COMPLETED",
            event_status="INFO" if result.status != "FAILED" else "ERROR",
            details={"resolved_status": publishing_request.request_status},
        )
    )
    await record_audit_event(
        db,
        action="job.publishing.reconciled",
        resource_type="job_publishing_request",
        actor_user_id=actor_user_id,
        resource_id=str(publishing_request.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={
            "job_id": str(publishing_request.job_id),
            "resolved_status": publishing_request.request_status,
        },
    )
    await db.commit()
    await db.refresh(publishing_request)
    return publishing_request


async def reconcile_unknown_publishing_requests(db: AsyncSession) -> list[str]:
    """Batch-reconcile all requests currently in PUBLISH_STATUS_UNKNOWN."""
    pending = (
        await db.execute(
            select(JobPublishingRequest).where(
                JobPublishingRequest.request_status == "PUBLISH_STATUS_UNKNOWN"
            )
        )
    ).scalars().all()
    reconciled_ids: list[str] = []
    for req in pending:
        await reconcile_publishing_request(db, publishing_request=req)
        reconciled_ids.append(str(req.id))
    return reconciled_ids
