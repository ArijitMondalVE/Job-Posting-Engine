"""Controlled publishing execution, update, and expiration service."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.integrations.publishing.base import PublishingProvider
from app.integrations.publishing.exceptions import (
    PublishingGateClosedError,
    PublishingProviderError,
    PublishingUnknownOutcomeError,
)
from app.integrations.publishing.factory import get_publishing_provider
from app.models.indeed import IndeedEmployerMapping, IndeedJobMapping, IndeedPartnerConfig
from app.models.job_generation import Job, JobGenerationVersion
from app.models.publishing import (
    JobApproval,
    JobPublishingAttempt,
    JobPublishingEvent,
    JobPublishingRequest,
)
from app.services.audit_service import record_audit_event
from app.services.publishing.eligibility_service import (
    evaluate_job_publishing_eligibility,
)
from app.services.publishing.indeed_mapper import (
    MAPPING_VERSION,
    build_sourced_posting_id,
    map_job_version_to_publishing_payload,
)
from app.services.publishing.lifecycle_service import transition_job_status


class PublishingError(ValueError):
    """Domain error for controlled publishing operations."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 409,
        code: str = "publishing_error",
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


async def _resolve_provider_for_request(
    db: AsyncSession, provider_name: str
) -> PublishingProvider:
    partner_cfg = (
        await db.execute(
            select(IndeedPartnerConfig).where(
                IndeedPartnerConfig.integration_name == "indeed_job_sync"
            )
        )
    ).scalar_one_or_none()
    return get_publishing_provider(
        provider_name,
        partner_approved=bool(partner_cfg and partner_cfg.partner_status == "APPROVED"),
        job_sync_provisioned=bool(
            partner_cfg and partner_cfg.job_sync_service_status == "PROVISIONED"
        ),
        required_scopes_present=bool(
            partner_cfg and partner_cfg.developer_agreement_status == "ACCEPTED"
        ),
    )


async def create_and_execute_publishing_request(
    db: AsyncSession,
    *,
    job: Job,
    actor_user_id: uuid.UUID,
    version_number: int | None = None,
    operation: str = "PUBLISH",
    confirmed_by_user: bool = False,
    idempotency_key: str | None = None,
    provider_override: str | None = None,
    provider_instance: PublishingProvider | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[JobPublishingRequest, bool]:
    """Create and execute an idempotent publishing or update request for an exact approved version."""
    if not confirmed_by_user:
        raise PublishingError(
            "Explicit user confirmation is required before publishing.",
            status_code=422,
            code="confirmation_required",
        )

    settings = get_settings()
    provider_name = (provider_override or settings.PUBLISHING_PROVIDER or "mock").strip().lower()
    resolved_key = idempotency_key or f"pub-{job.id}-{operation.lower()}-{uuid.uuid4().hex[:12]}"

    # Idempotency replay check
    existing_req = (
        await db.execute(
            select(JobPublishingRequest).where(
                JobPublishingRequest.idempotency_key == resolved_key
            )
        )
    ).scalar_one_or_none()
    if existing_req is not None:
        if existing_req.job_id != job.id:
            raise PublishingError(
                "Idempotency key belongs to a different job.",
                status_code=409,
                code="idempotency_conflict",
            )
        return existing_req, True

    target_ver_num = version_number or job.current_version_number
    version = (
        await db.execute(
            select(JobGenerationVersion).where(
                JobGenerationVersion.job_id == job.id,
                JobGenerationVersion.version_number == target_ver_num,
            )
        )
    ).scalar_one_or_none()
    if version is None:
        raise PublishingError("Target job version not found.", status_code=404, code="version_not_found")

    approval = (
        await db.execute(
            select(JobApproval).where(
                JobApproval.job_id == job.id,
                JobApproval.job_version_id == version.id,
                JobApproval.approval_status == "APPROVED",
            )
        )
    ).scalar_one_or_none()
    if approval is None:
        raise PublishingError(
            f"Version v{version.version_number} is not approved. Only exact approved versions can be published.",
            status_code=409,
            code="approval_version_mismatch",
        )

    eligibility = await evaluate_job_publishing_eligibility(
        db,
        job=job,
        version=version,
        actor_user_id=actor_user_id,
        target_provider=provider_name,
    )
    if eligibility.outcome == "INELIGIBLE":
        raise PublishingError(
            f"Publishing blocked by eligibility checks: {', '.join(eligibility.failure_reasons)}",
            status_code=409,
            code=eligibility.failure_reasons[0]
            if eligibility.failure_reasons
            else "publishing_ineligible",
        )

    employer_mapping = (
        await db.execute(
            select(IndeedEmployerMapping).where(
                IndeedEmployerMapping.company_id == job.company_id,
                IndeedEmployerMapping.mapping_status == "MAPPED",
            )
        )
    ).scalar_one_or_none()

    job_mapping = (
        await db.execute(
            select(IndeedJobMapping).where(IndeedJobMapping.internal_job_id == job.id)
        )
    ).scalar_one_or_none()
    sourced_id = (
        job_mapping.sourced_posting_id
        if job_mapping is not None
        else build_sourced_posting_id(job)
    )

    env_label = "mock" if provider_name == "mock" else settings.INDEED_ENVIRONMENT
    pub_req = JobPublishingRequest(
        job_id=job.id,
        job_version_id=version.id,
        company_id=job.company_id,
        approval_id=approval.id,
        requested_by=actor_user_id,
        provider=provider_name,
        environment=env_label,
        operation=operation,
        request_status="PUBLISH_REQUESTED",
        idempotency_key=resolved_key,
        attempt_count=1,
        sourced_posting_id=sourced_id,
        mapping_version=MAPPING_VERSION,
        confirmed_by_user=True,
    )
    db.add(pub_req)
    await db.flush()

    db.add(
        JobPublishingEvent(
            publishing_request_id=pub_req.id,
            job_id=job.id,
            company_id=job.company_id,
            event_type="REQUEST_CREATED",
            event_status="INFO",
            details={"operation": operation, "provider": provider_name, "environment": env_label},
        )
    )

    payload = map_job_version_to_publishing_payload(
        job=job,
        version=version,
        employer_mapping=employer_mapping,
        idempotency_key=resolved_key,
        existing_sourced_posting_id=sourced_id,
    )
    provider = provider_instance or await _resolve_provider_for_request(db, provider_name)

    attempt = JobPublishingAttempt(
        publishing_request_id=pub_req.id,
        attempt_number=1,
        provider=provider.provider_name,
        environment=env_label,
        request_reference=f"req-{pub_req.id.hex[:12]}",
        status="STARTED",
    )
    db.add(attempt)
    await db.commit()

    # Execute provider outside open DB transaction
    try:
        if operation == "UPDATE":
            result = await provider.update_job(payload)
        else:
            result = await provider.publish_job(payload)
    except PublishingUnknownOutcomeError as exc:
        pub_req.request_status = "PUBLISH_STATUS_UNKNOWN"
        pub_req.error_code = exc.code
        pub_req.error_message_safe = str(exc)
        attempt.status = "UNKNOWN"
        attempt.error_category = exc.code
        attempt.safe_error_details = str(exc)
        attempt.completed_at = datetime.now(UTC)
        job.status = transition_job_status(job.status, "PUBLISH_STATUS_UNKNOWN")
        db.add(
            JobPublishingEvent(
                publishing_request_id=pub_req.id,
                job_id=job.id,
                company_id=job.company_id,
                event_type="PUBLISH_OUTCOME_UNKNOWN",
                event_status="WARNING",
                details={"error_code": exc.code},
            )
        )
        await record_audit_event(
            db,
            action="job.publishing.outcome_unknown",
            resource_type="job_publishing_request",
            actor_user_id=actor_user_id,
            resource_id=str(pub_req.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"job_id": str(job.id), "error_code": exc.code},
        )
        await db.commit()
        await db.refresh(pub_req)
        return pub_req, False
    except PublishingGateClosedError as exc:
        pub_req.request_status = "PUBLISH_FAILED"
        pub_req.error_code = exc.code
        pub_req.error_message_safe = str(exc)
        pub_req.completed_at = datetime.now(UTC)
        attempt.status = "FAILED"
        attempt.error_category = exc.code
        attempt.safe_error_details = str(exc)
        attempt.completed_at = datetime.now(UTC)
        job.status = transition_job_status(job.status, "PUBLISH_FAILED")
        db.add(
            JobPublishingEvent(
                publishing_request_id=pub_req.id,
                job_id=job.id,
                company_id=job.company_id,
                event_type="PUBLISH_FAILED",
                event_status="ERROR",
                details={"error_code": exc.code},
            )
        )
        await record_audit_event(
            db,
            action="job.publishing.gate_blocked",
            resource_type="job_publishing_request",
            actor_user_id=actor_user_id,
            resource_id=str(pub_req.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"job_id": str(job.id), "error_code": exc.code},
        )
        await db.commit()
        await db.refresh(pub_req)
        return pub_req, False
    except PublishingProviderError as exc:
        pub_req.request_status = "PUBLISH_FAILED"
        pub_req.error_code = exc.code
        pub_req.error_message_safe = str(exc)
        pub_req.completed_at = datetime.now(UTC)
        attempt.status = "FAILED"
        attempt.error_category = exc.code
        attempt.safe_error_details = str(exc)
        attempt.completed_at = datetime.now(UTC)
        job.status = transition_job_status(job.status, "PUBLISH_FAILED")
        db.add(
            JobPublishingEvent(
                publishing_request_id=pub_req.id,
                job_id=job.id,
                company_id=job.company_id,
                event_type="PUBLISH_FAILED",
                event_status="ERROR",
                details={"error_code": exc.code},
            )
        )
        await record_audit_event(
            db,
            action="job.publishing.failed",
            resource_type="job_publishing_request",
            actor_user_id=actor_user_id,
            resource_id=str(pub_req.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"job_id": str(job.id), "error_code": exc.code},
        )
        await db.commit()
        await db.refresh(pub_req)
        return pub_req, False

    # Success
    now = datetime.now(UTC)
    pub_req.request_status = "PUBLISHED"
    pub_req.provider_reference = result.provider_reference
    pub_req.completed_at = now
    attempt.status = "SUCCEEDED"
    attempt.response_reference = result.provider_reference
    attempt.completed_at = now
    if version.version_number == job.current_version_number:
        job.status = transition_job_status(job.status, "PUBLISHED")
    job.updated_by = actor_user_id

    if job_mapping is None:
        job_mapping = IndeedJobMapping(
            company_id=job.company_id,
            internal_job_id=job.id,
            indeed_employer_id=(
                employer_mapping.indeed_employer_id if employer_mapping else None
            ),
            indeed_job_posting_id=result.provider_reference,
            sourced_posting_id=sourced_id,
            job_sync_status="MOCK_PUBLISHED" if result.is_mock else "PUBLISHED",
            last_synced_at=now,
        )
        db.add(job_mapping)
    else:
        job_mapping.indeed_job_posting_id = result.provider_reference
        job_mapping.job_sync_status = "MOCK_PUBLISHED" if result.is_mock else "PUBLISHED"
        job_mapping.last_synced_at = now

    db.add(
        JobPublishingEvent(
            publishing_request_id=pub_req.id,
            job_id=job.id,
            company_id=job.company_id,
            event_type="PUBLISH_SUCCEEDED",
            event_status="SUCCESS",
            details={
                "is_mock": result.is_mock,
                "environment": result.environment,
                "provider_reference": result.provider_reference,
            },
        )
    )
    await record_audit_event(
        db,
        action="job.publishing.succeeded",
        resource_type="job_publishing_request",
        actor_user_id=actor_user_id,
        resource_id=str(pub_req.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={
            "job_id": str(job.id),
            "job_version_id": str(version.id),
            "is_mock": result.is_mock,
            "environment": result.environment,
        },
    )
    await db.commit()
    await db.refresh(pub_req)
    return pub_req, False


async def expire_published_job(
    db: AsyncSession,
    *,
    job: Job,
    actor_user_id: uuid.UUID,
    reason: str | None = None,
    provider_override: str | None = None,
    provider_instance: PublishingProvider | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> JobPublishingRequest:
    """Expire a published job without deleting mappings or history."""
    job_mapping = (
        await db.execute(
            select(IndeedJobMapping).where(IndeedJobMapping.internal_job_id == job.id)
        )
    ).scalar_one_or_none()
    has_active_mapping = (
        job_mapping is not None
        and job_mapping.job_sync_status in {"PUBLISHED", "MOCK_PUBLISHED"}
    )
    if (
        job.status not in {"PUBLISHED", "PUBLISH_STATUS_UNKNOWN", "EXPIRY_PENDING"}
        and not has_active_mapping
    ):
        raise PublishingError(
            f"Job in status '{job.status}' cannot be expired.",
            status_code=409,
            code="invalid_expire_state",
        )

    settings = get_settings()
    provider_name = (provider_override or settings.PUBLISHING_PROVIDER or "mock").strip().lower()
    env_label = "mock" if provider_name == "mock" else settings.INDEED_ENVIRONMENT

    version = (
        await db.execute(
            select(JobGenerationVersion).where(
                JobGenerationVersion.job_id == job.id,
                JobGenerationVersion.version_number == job.current_version_number,
            )
        )
    ).scalar_one()

    employer_mapping = (
        await db.execute(
            select(IndeedEmployerMapping).where(
                IndeedEmployerMapping.company_id == job.company_id,
                IndeedEmployerMapping.mapping_status == "MAPPED",
            )
        )
    ).scalar_one_or_none()

    sourced_id = (
        job_mapping.sourced_posting_id
        if job_mapping is not None
        else build_sourced_posting_id(job)
    )
    idem_key = f"exp-{job.id}-{uuid.uuid4().hex[:12]}"

    pub_req = JobPublishingRequest(
        job_id=job.id,
        job_version_id=version.id,
        company_id=job.company_id,
        requested_by=actor_user_id,
        provider=provider_name,
        environment=env_label,
        operation="EXPIRE",
        request_status="EXPIRY_PENDING",
        idempotency_key=idem_key,
        attempt_count=1,
        sourced_posting_id=sourced_id,
        confirmed_by_user=True,
    )
    db.add(pub_req)
    await db.commit()

    provider = provider_instance or await _resolve_provider_for_request(db, provider_name)
    result = await provider.expire_job(
        sourced_posting_id=sourced_id,
        indeed_employer_id=(
            employer_mapping.indeed_employer_id if employer_mapping else f"unmapped-{job.company_id}"
        ),
        idempotency_key=idem_key,
    )

    now = datetime.now(UTC)
    pub_req.request_status = "EXPIRED"
    pub_req.provider_reference = result.provider_reference
    pub_req.completed_at = now
    if job.status in {"PUBLISHED", "PUBLISH_STATUS_UNKNOWN", "EXPIRY_PENDING"}:
        job.status = transition_job_status(job.status, "EXPIRED")
    job.updated_by = actor_user_id

    if job_mapping is not None:
        job_mapping.job_sync_status = "EXPIRED"
        job_mapping.last_synced_at = now

    db.add(
        JobPublishingEvent(
            publishing_request_id=pub_req.id,
            job_id=job.id,
            company_id=job.company_id,
            event_type="JOB_EXPIRED",
            event_status="SUCCESS",
            details={"reason": reason, "is_mock": result.is_mock},
        )
    )
    await record_audit_event(
        db,
        action="job.publishing.expired",
        resource_type="job_publishing_request",
        actor_user_id=actor_user_id,
        resource_id=str(pub_req.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={"job_id": str(job.id), "reason": reason},
    )
    await db.commit()
    await db.refresh(pub_req)
    return pub_req


async def list_publishing_requests_paginated(
    db: AsyncSession,
    *,
    company_id: uuid.UUID | None = None,
    accessible_company_ids: list[uuid.UUID] | None = None,
    request_status: str | None = None,
    job_id: uuid.UUID | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[JobPublishingRequest], int]:
    """List publishing requests with tenant isolation."""
    stmt = select(JobPublishingRequest)
    count_stmt = select(func.count(JobPublishingRequest.id))

    if company_id is not None:
        stmt = stmt.where(JobPublishingRequest.company_id == company_id)
        count_stmt = count_stmt.where(JobPublishingRequest.company_id == company_id)
    elif accessible_company_ids is not None:
        stmt = stmt.where(JobPublishingRequest.company_id.in_(accessible_company_ids))
        count_stmt = count_stmt.where(
            JobPublishingRequest.company_id.in_(accessible_company_ids)
        )

    if request_status:
        stmt = stmt.where(JobPublishingRequest.request_status == request_status)
        count_stmt = count_stmt.where(
            JobPublishingRequest.request_status == request_status
        )

    if job_id is not None:
        stmt = stmt.where(JobPublishingRequest.job_id == job_id)
        count_stmt = count_stmt.where(JobPublishingRequest.job_id == job_id)

    total = (await db.execute(count_stmt)).scalar_one()
    items = (
        await db.execute(
            stmt.order_by(JobPublishingRequest.requested_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()
    return list(items), int(total)
