"""Publishing eligibility engine combining Phase 6 Indeed eligibility with Phase 8 job checks."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.company import Company
from app.models.indeed import (
    IndeedClientIntegration,
    IndeedPartnerConfig,
)
from app.models.job_generation import Job, JobGenerationVersion
from app.models.publishing import (
    JobApproval,
    JobPublishingEligibilityEvaluation,
    JobPublishingRequest,
)
from app.services.audit_service import record_audit_event
from app.services.indeed_service import IndeedService


async def evaluate_job_publishing_eligibility(
    db: AsyncSession,
    *,
    job: Job,
    version: JobGenerationVersion,
    actor_user_id: uuid.UUID,
    target_provider: str | None = None,
) -> JobPublishingEligibilityEvaluation:
    """Evaluate company, Indeed partner, and exact-version job publishing eligibility."""
    settings = get_settings()
    provider_name = (target_provider or settings.PUBLISHING_PROVIDER or "mock").strip().lower()

    company = (
        await db.execute(select(Company).where(Company.id == job.company_id))
    ).scalar_one_or_none()

    failure_reasons: list[str] = []
    warnings: list[str] = []
    remediation_actions: list[str] = []

    if company is None:
        failure_reasons.append("company_not_found")
    else:
        indeed_eval = await IndeedService().evaluate_eligibility(
            db, company=company, settings=settings, actor_user_id=actor_user_id
        )
        failure_reasons.extend(indeed_eval.failed_checks)
        warnings.extend(indeed_eval.warnings)
        for req in indeed_eval.missing_requirements:
            if req not in failure_reasons:
                failure_reasons.append(req)
        if (
            company.lifecycle_status != "ACTIVE_PAID_CLIENT"
            and "company_not_active_paid_client" not in failure_reasons
        ):
            failure_reasons.append("company_not_active_paid_client")
            remediation_actions.append(
                "Activate company lifecycle to ACTIVE_PAID_CLIENT."
            )

    # Check client integration opt-out / disabled
    client_int = (
        await db.execute(
            select(IndeedClientIntegration).where(
                IndeedClientIntegration.company_id == job.company_id
            )
        )
    ).scalar_one_or_none()
    if client_int is not None and client_int.integration_status in {"OPTED_OUT", "DISABLED"}:
        failure_reasons.append(f"client_integration_{client_int.integration_status.lower()}")

    # Check exact version approval
    approved_record = (
        await db.execute(
            select(JobApproval).where(
                JobApproval.job_id == job.id,
                JobApproval.job_version_id == version.id,
                JobApproval.approval_status == "APPROVED",
            )
        )
    ).scalar_one_or_none()
    if approved_record is None:
        failure_reasons.append("job_version_not_approved")
        remediation_actions.append(
            f"Obtain human approval specifically for version v{version.version_number}."
        )

    if job.status == "ARCHIVED":
        failure_reasons.append("job_archived")

    if (version.validation_result or {}).get("is_valid") is not True:
        failure_reasons.append("job_validation_failed")
        remediation_actions.append("Resolve deterministic validation errors.")

    if version.quality_score < settings.PUBLISHING_MIN_QUALITY_SCORE:
        failure_reasons.append("job_quality_below_minimum")
        remediation_actions.append(
            f"Improve job quality score to at least {settings.PUBLISHING_MIN_QUALITY_SCORE}."
        )

    # Duplicate active publishing request check
    active_req = (
        await db.execute(
            select(JobPublishingRequest).where(
                JobPublishingRequest.job_id == job.id,
                JobPublishingRequest.job_version_id == version.id,
                JobPublishingRequest.request_status.in_(
                    ["PUBLISH_REQUESTED", "PUBLISHING", "PUBLISH_STATUS_UNKNOWN"]
                ),
            )
        )
    ).scalar_one_or_none()
    if active_req is not None:
        failure_reasons.append("duplicate_active_publishing_request")

    # Live Indeed partner gate check (when targeting indeed)
    if provider_name == "indeed":
        partner_cfg = (
            await db.execute(
                select(IndeedPartnerConfig).where(
                    IndeedPartnerConfig.integration_name == "indeed_job_sync"
                )
            )
        ).scalar_one_or_none()
        if (
            partner_cfg is None
            or partner_cfg.partner_status != "APPROVED"
            or partner_cfg.job_sync_service_status != "PROVISIONED"
            or not settings.INDEED_PRODUCTION_PUBLISHING_ENABLED
            or not (settings.INDEED_CLIENT_ID and settings.INDEED_CLIENT_SECRET)
        ):
            failure_reasons.append("production_publishing_disabled")
            remediation_actions.append(
                "Establish Indeed ATS Partner approval, Job Sync provisioning, and production credentials."
            )

    deduped_failures = list(dict.fromkeys(failure_reasons))
    if deduped_failures:
        outcome = "INELIGIBLE"
    elif warnings:
        outcome = "REQUIRES_REVIEW"
    else:
        outcome = "ELIGIBLE"

    evaluation = JobPublishingEligibilityEvaluation(
        company_id=job.company_id,
        job_id=job.id,
        job_version_id=version.id,
        outcome=outcome,
        checks={
            "target_provider": provider_name,
            "approved_version_verified": approved_record is not None,
            "validation_passed": (version.validation_result or {}).get("is_valid") is True,
            "quality_score": version.quality_score,
            "min_quality_score": settings.PUBLISHING_MIN_QUALITY_SCORE,
            "no_duplicate_active_request": active_req is None,
        },
        failure_reasons=deduped_failures,
        warnings=list(dict.fromkeys(warnings)),
        remediation_actions=list(dict.fromkeys(remediation_actions)),
        evaluated_by=actor_user_id,
    )
    db.add(evaluation)
    await record_audit_event(
        db,
        action="job.publishing.eligibility_evaluated",
        resource_type="job_publishing_eligibility",
        actor_user_id=actor_user_id,
        resource_id=str(job.id),
        metadata={
            "company_id": str(job.company_id),
            "job_version_id": str(version.id),
            "outcome": outcome,
            "failure_reasons": deduped_failures,
        },
    )
    await db.commit()
    await db.refresh(evaluation)
    return evaluation
