"""Explicit registry of safe, registered step handlers delegating to Phases 3-9."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.company import Company
from app.models.job_generation import Job, JobGenerationVersion
from app.models.onboarding import CompanyAuthorization
from app.services.indeed_service import IndeedService
from app.services.job_generation.generation_service import (
    generate_job_draft,
    validate_job_record,
)
from app.services.job_modification.proposal_service import create_modification_proposal
from app.services.job_modification.remote_eligibility_service import (
    evaluate_remote_eligibility,
)
from app.services.publishing.eligibility_service import (
    evaluate_job_publishing_eligibility,
)
from app.services.publishing.publishing_service import (
    create_and_execute_publishing_request,
)
from app.services.publishing.reconciliation_service import (
    reconcile_unknown_publishing_requests,
)


class StepExecutionError(Exception):
    """Structured error raised by a step handler with classification code."""

    def __init__(self, message: str, *, error_code: str = "step_failed") -> None:
        super().__init__(message)
        self.error_code = error_code


REGISTERED_HANDLER_TYPES = {
    "COMPANY_DISCOVERY",
    "COMPANY_VERIFICATION",
    "COMPANY_AUTHORIZATION_CHECK",
    "DOMAIN_VERIFICATION",
    "DNS_PLAN_GENERATION",
    "DNS_EXECUTION",
    "EMAIL_CONFIGURATION",
    "JOB_GENERATION",
    "JOB_VALIDATION",
    "JOB_QUALITY_EVALUATION",
    "JOB_MODIFICATION",
    "REMOTE_ELIGIBILITY",
    "JOB_APPROVAL_WAIT",
    "PUBLISHING_ELIGIBILITY",
    "JOB_PUBLISHING",
    "PUBLISHING_RECONCILIATION",
    "MAINTENANCE_CHECK",
}

SENSITIVE_HANDLERS = {
    "DNS_EXECUTION",
    "EMAIL_CONFIGURATION",
    "JOB_GENERATION",
    "JOB_MODIFICATION",
    "JOB_PUBLISHING",
}


async def revalidate_company_authorization(
    db: AsyncSession, company_id: uuid.UUID | None
) -> None:
    """Re-verify company is active and has non-revoked authorization before sensitive steps."""
    if company_id is None:
        return
    company = (
        await db.execute(select(Company).where(Company.id == company_id))
    ).scalar_one_or_none()
    if company is None:
        raise StepExecutionError("Company not found.", error_code="invalid_job_data")
    if company.lifecycle_status == "SUSPENDED":
        raise StepExecutionError(
            "Company is suspended.", error_code="company_suspended"
        )
    if company.lifecycle_status == "OPTED_OUT":
        raise StepExecutionError(
            "Company has opted out.", error_code="company_opted_out"
        )
    auth = (
        await db.execute(
            select(CompanyAuthorization).where(
                CompanyAuthorization.company_id == company_id,
                CompanyAuthorization.authorization_status == "APPROVED",
                CompanyAuthorization.revoked_at.is_(None),
            )
        )
    ).scalars().first()
    if auth is None:
        raise StepExecutionError(
            "Company authorization missing or revoked.",
            error_code="authorization_revoked",
        )


StepHandler = Callable[
    [AsyncSession, uuid.UUID | None, uuid.UUID | None, dict[str, Any], dict[str, Any]],
    Awaitable[dict[str, Any]],
]


async def _handle_company_auth_check(
    db: AsyncSession,
    company_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    step_config: dict[str, Any],
    context: dict[str, Any],
) -> dict[str, Any]:
    await revalidate_company_authorization(db, company_id)
    return {"authorized": True, "company_id": str(company_id)}


async def _handle_job_generation(
    db: AsyncSession,
    company_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    step_config: dict[str, Any],
    context: dict[str, Any],
) -> dict[str, Any]:
    if company_id is None or actor_id is None:
        raise StepExecutionError(
            "company_id and actor_id are required for JOB_GENERATION.",
            error_code="invalid_job_data",
        )
    payload = {
        "role_title": step_config.get("role_title") or context.get("role_title") or "Software Engineer",
        "employment_type": step_config.get("employment_type", "FULL_TIME"),
        "workplace_type": step_config.get("workplace_type", "ONSITE"),
        "skills": step_config.get("skills") or context.get("skills") or ["Python"],
    }
    res = await generate_job_draft(
        db,
        company_id=company_id,
        payload=payload,
        actor_user_id=actor_id,
        idempotency_key=context.get("step_idempotency_key"),
    )
    return {
        "job_id": str(res["job"].id),
        "version_id": str(res["version"].id),
        "quality_score": res["quality_evaluation"].overall_score,
    }


async def _handle_job_validation(
    db: AsyncSession,
    company_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    step_config: dict[str, Any],
    context: dict[str, Any],
) -> dict[str, Any]:
    job_id_str = step_config.get("job_id") or context.get("job_id")
    if not job_id_str or actor_id is None:
        raise StepExecutionError("job_id missing.", error_code="invalid_job_data")
    job = (
        await db.execute(select(Job).where(Job.id == uuid.UUID(str(job_id_str))))
    ).scalar_one_or_none()
    if job is None:
        raise StepExecutionError("Job not found.", error_code="invalid_job_data")
    updated, val_res, quality = await validate_job_record(
        db, job=job, actor_user_id=actor_id
    )
    return {
        "job_id": str(updated.id),
        "status": updated.status,
        "is_valid": val_res.get("is_valid"),
        "quality_score": quality.overall_score,
    }


async def _handle_job_modification(
    db: AsyncSession,
    company_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    step_config: dict[str, Any],
    context: dict[str, Any],
) -> dict[str, Any]:
    job_id_str = step_config.get("job_id") or context.get("job_id")
    if not job_id_str or actor_id is None:
        raise StepExecutionError("job_id missing.", error_code="invalid_job_data")
    job = (
        await db.execute(select(Job).where(Job.id == uuid.UUID(str(job_id_str))))
    ).scalar_one_or_none()
    if job is None:
        raise StepExecutionError("Job not found.", error_code="invalid_job_data")
    proposal, _ = await create_modification_proposal(
        db,
        job=job,
        actor_user_id=actor_id,
        proposal_type=step_config.get("proposal_type", "DESCRIPTION_OPTIMIZATION"),
        instructions=step_config.get("instructions"),
        idempotency_key=context.get("step_idempotency_key"),
    )
    return {"proposal_id": str(proposal.id), "proposal_status": proposal.status}


async def _handle_remote_eligibility(
    db: AsyncSession,
    company_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    step_config: dict[str, Any],
    context: dict[str, Any],
) -> dict[str, Any]:
    job_id_str = step_config.get("job_id") or context.get("job_id")
    if not job_id_str or actor_id is None:
        raise StepExecutionError("job_id missing.", error_code="invalid_job_data")
    job = (
        await db.execute(select(Job).where(Job.id == uuid.UUID(str(job_id_str))))
    ).scalar_one()
    ver = (
        await db.execute(
            select(JobGenerationVersion).where(
                JobGenerationVersion.job_id == job.id,
                JobGenerationVersion.version_number == job.current_version_number,
            )
        )
    ).scalar_one()
    res = await evaluate_remote_eligibility(
        db,
        job=job,
        version=ver,
        target_work_arrangement=step_config.get("target_work_arrangement", "HYBRID"),
        actor_user_id=actor_id,
        company_policy_permits=step_config.get("company_policy_permits"),
    )
    return {"evaluation_id": str(res.id), "result": res.result}


async def _handle_publishing_eligibility(
    db: AsyncSession,
    company_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    step_config: dict[str, Any],
    context: dict[str, Any],
) -> dict[str, Any]:
    job_id_str = step_config.get("job_id") or context.get("job_id")
    if not job_id_str or actor_id is None:
        raise StepExecutionError("job_id missing.", error_code="invalid_job_data")
    job = (
        await db.execute(select(Job).where(Job.id == uuid.UUID(str(job_id_str))))
    ).scalar_one()
    ver = (
        await db.execute(
            select(JobGenerationVersion).where(
                JobGenerationVersion.job_id == job.id,
                JobGenerationVersion.version_number == job.current_version_number,
            )
        )
    ).scalar_one()
    eval_res = await evaluate_job_publishing_eligibility(
        db,
        job=job,
        version=ver,
        actor_user_id=actor_id,
        target_provider=step_config.get("target_provider", "mock"),
    )
    if eval_res.outcome == "INELIGIBLE":
        raise StepExecutionError(
            f"Publishing ineligible: {', '.join(eval_res.failure_reasons)}",
            error_code="eligibility_failed",
        )
    return {"eligibility_id": str(eval_res.id), "outcome": eval_res.outcome}


async def _handle_job_publishing(
    db: AsyncSession,
    company_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    step_config: dict[str, Any],
    context: dict[str, Any],
) -> dict[str, Any]:
    job_id_str = step_config.get("job_id") or context.get("job_id")
    if not job_id_str or actor_id is None:
        raise StepExecutionError("job_id missing.", error_code="invalid_job_data")
    job = (
        await db.execute(select(Job).where(Job.id == uuid.UUID(str(job_id_str))))
    ).scalar_one()
    pub_req, replay = await create_and_execute_publishing_request(
        db,
        job=job,
        actor_user_id=actor_id,
        confirmed_by_user=bool(step_config.get("confirmed_by_user", False)),
        idempotency_key=context.get("step_idempotency_key"),
        provider_override=step_config.get("provider", "mock"),
    )
    if pub_req.request_status == "PUBLISH_STATUS_UNKNOWN":
        raise StepExecutionError(
            "Publishing outcome unknown; reconciliation required.",
            error_code="unknown_outcome",
        )
    return {
        "publishing_request_id": str(pub_req.id),
        "request_status": pub_req.request_status,
        "idempotent_replay": replay,
    }


async def _handle_publishing_reconciliation(
    db: AsyncSession,
    company_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    step_config: dict[str, Any],
    context: dict[str, Any],
) -> dict[str, Any]:
    reconciled_ids = await reconcile_unknown_publishing_requests(db)
    return {"reconciled_count": len(reconciled_ids), "reconciled_ids": reconciled_ids}


async def _handle_maintenance_check(
    db: AsyncSession,
    company_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    step_config: dict[str, Any],
    context: dict[str, Any],
) -> dict[str, Any]:
    if company_id is not None:
        company = (
            await db.execute(select(Company).where(Company.id == company_id))
        ).scalar_one_or_none()
        if company is not None and actor_id is not None:
            await IndeedService().evaluate_eligibility(
                db, company=company, settings=get_settings(), actor_user_id=actor_id
            )
    reconciled = await reconcile_unknown_publishing_requests(db)
    return {"maintenance_checked": True, "reconciled_unknown_count": len(reconciled)}


async def _handle_noop_checkpoint(
    db: AsyncSession,
    company_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    step_config: dict[str, Any],
    context: dict[str, Any],
) -> dict[str, Any]:
    if step_config.get("simulate_error_code"):
        raise StepExecutionError(
            str(step_config.get("simulate_error_message", "Simulated failure")),
            error_code=str(step_config["simulate_error_code"]),
        )
    return {"completed": True, "handler_mode": "delegated"}


HANDLER_REGISTRY: dict[str, StepHandler] = {
    "COMPANY_DISCOVERY": _handle_noop_checkpoint,
    "COMPANY_VERIFICATION": _handle_noop_checkpoint,
    "COMPANY_AUTHORIZATION_CHECK": _handle_company_auth_check,
    "DOMAIN_VERIFICATION": _handle_noop_checkpoint,
    "DNS_PLAN_GENERATION": _handle_noop_checkpoint,
    "DNS_EXECUTION": _handle_noop_checkpoint,
    "EMAIL_CONFIGURATION": _handle_noop_checkpoint,
    "JOB_GENERATION": _handle_job_generation,
    "JOB_VALIDATION": _handle_job_validation,
    "JOB_QUALITY_EVALUATION": _handle_job_validation,
    "JOB_MODIFICATION": _handle_job_modification,
    "REMOTE_ELIGIBILITY": _handle_remote_eligibility,
    "JOB_APPROVAL_WAIT": _handle_noop_checkpoint,
    "PUBLISHING_ELIGIBILITY": _handle_publishing_eligibility,
    "JOB_PUBLISHING": _handle_job_publishing,
    "PUBLISHING_RECONCILIATION": _handle_publishing_reconciliation,
    "MAINTENANCE_CHECK": _handle_maintenance_check,
}


def validate_handler_type(handler_type: str) -> None:
    """Ensure only explicitly registered handler types are allowed (no arbitrary code)."""
    if handler_type not in REGISTERED_HANDLER_TYPES:
        raise ValueError(f"Unregistered workflow step handler_type: {handler_type}")
