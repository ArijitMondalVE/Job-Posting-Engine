"""Orchestration service for AI job modification proposals and version creation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.ai.base import AIProvider
from app.integrations.ai.exceptions import AIProviderError
from app.integrations.ai.schemas import AIGeneratedJobOutput
from app.models.job_generation import (
    Job,
    JobGenerationVersion,
    JobQualityEvaluation,
)
from app.models.job_modification import JobModificationAction, JobModificationProposal
from app.services.audit_service import record_audit_event
from app.services.job_generation.company_context_service import get_company_context
from app.services.job_generation.duplicate_detection_service import normalize_job_title
from app.services.job_generation.job_quality_service import evaluate_job_quality
from app.services.job_generation.job_validator import validate_generated_job
from app.services.job_generation.prompt_builder import PROMPT_VERSION
from app.services.job_generation.version_service import create_immutable_version
from app.services.job_modification.modification_lifecycle_service import (
    MODIFICATION_TYPES,
    WORK_ARRANGEMENTS,
    transition_proposal_status,
)
from app.services.job_modification.modification_validation_service import (
    ensure_modification_authorized,
    validate_modification_proposal,
)
from app.services.job_modification.optimization_service import (
    generate_modified_job_output,
)
from app.services.job_modification.provenance_service import (
    classify_modification_provenance,
)
from app.services.job_modification.remote_eligibility_service import (
    evaluate_remote_eligibility,
)
from app.services.job_modification.version_comparison_service import (
    compute_structured_comparison,
)


class ModificationProposalError(ValueError):
    """Domain error for modification proposal operations."""

    def __init__(self, message: str, *, status_code: int = 409) -> None:
        super().__init__(message)
        self.status_code = status_code


async def create_modification_proposal(
    db: AsyncSession,
    *,
    job: Job,
    actor_user_id: uuid.UUID,
    proposal_type: str,
    instructions: str | None = None,
    target_work_arrangement: str | None = None,
    source_version_number: int | None = None,
    company_policy_permits_target: bool | None = None,
    eligible_regions: list[str] | None = None,
    user_confirmed_inputs: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    provider_override: str | None = None,
    ai_provider: AIProvider | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[JobModificationProposal, bool]:
    """Create a grounded AI modification proposal without mutating the job."""
    if proposal_type not in MODIFICATION_TYPES:
        raise ModificationProposalError(
            f"Unsupported proposal_type: {proposal_type}", status_code=422
        )

    await ensure_modification_authorized(db, job.company_id)

    resolved_key = idempotency_key or f"mod-{job.id}-{uuid.uuid4().hex[:12]}"
    existing = (
        await db.execute(
            select(JobModificationProposal).where(
                JobModificationProposal.idempotency_key == resolved_key
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        if existing.job_id != job.id:
            raise ModificationProposalError(
                "Idempotency key belongs to a different job.", status_code=409
            )
        return existing, True

    ver_num = source_version_number or job.current_version_number
    source_version = (
        await db.execute(
            select(JobGenerationVersion).where(
                JobGenerationVersion.job_id == job.id,
                JobGenerationVersion.version_number == ver_num,
            )
        )
    ).scalar_one_or_none()
    if source_version is None:
        raise ModificationProposalError("Source job version not found.", status_code=404)

    orig_arr = (job.work_arrangement or "ONSITE").upper()
    target_arr = (target_work_arrangement or orig_arr).upper()
    if target_arr not in WORK_ARRANGEMENTS:
        raise ModificationProposalError(
            f"Unsupported work arrangement: {target_arr}", status_code=422
        )

    # Evaluate remote/hybrid eligibility if arrangement changes
    remote_eval = None
    if target_arr != orig_arr or target_arr in {"REMOTE", "HYBRID"}:
        remote_eval = await evaluate_remote_eligibility(
            db,
            job=job,
            version=source_version,
            target_work_arrangement=target_arr,
            actor_user_id=actor_user_id,
            company_policy_permits=company_policy_permits_target,
            eligible_regions=eligible_regions,
            ip_address=ip_address,
            user_agent=user_agent,
        )

    company_context = await get_company_context(db, job.company_id)
    source_output = dict(source_version.structured_output or job.structured_data or {})
    confirmed_inputs = dict(user_confirmed_inputs or {})
    if company_policy_permits_target is not None:
        confirmed_inputs["company_policy_permits_target"] = company_policy_permits_target

    try:
        ai_res = await generate_modified_job_output(
            company_context=company_context,
            source_output=source_output,
            modification_type=proposal_type,
            instructions=instructions,
            target_work_arrangement=target_arr,
            user_confirmed_inputs=confirmed_inputs,
            provider_override=provider_override,
            ai_provider=ai_provider,
        )
    except (AIProviderError, ValueError) as exc:
        failed_prop = JobModificationProposal(
            company_id=job.company_id,
            job_id=job.id,
            source_version_id=source_version.id,
            proposal_type=proposal_type,
            status="FAILED",
            original_work_arrangement=orig_arr,
            proposed_work_arrangement=target_arr,
            requested_changes={"instructions": instructions, "error": str(exc)},
            proposed_changes={},
            provenance_data={},
            validation_result={"is_valid": False, "errors": [{"message": str(exc)}]},
            quality_score=0,
            ai_provider=provider_override or "mock",
            ai_model="unavailable",
            idempotency_key=resolved_key,
            created_by=actor_user_id,
            completed_at=datetime.now(UTC),
        )
        db.add(failed_prop)
        await db.commit()
        await db.refresh(failed_prop)
        return failed_prop, False

    proposed_dict = ai_res.output.model_dump()
    provenance_data = classify_modification_provenance(
        source_output=source_output,
        proposed_output=proposed_dict,
        user_confirmed_inputs=confirmed_inputs,
        company_allowed_facts=company_context.allowed_facts,
    )
    validation_result = validate_modification_proposal(
        source_output=source_output,
        proposed_output=ai_res.output,
        provenance_data=provenance_data,
    )
    comparison_data, material_summary = compute_structured_comparison(
        source_output, proposed_dict
    )

    val_obj = validate_generated_job(ai_res.output, generation_input=None)
    quality = evaluate_job_quality(ai_res.output, val_obj, company_context)

    if remote_eval is not None and remote_eval.result in {
        "INELIGIBLE",
        "INSUFFICIENT_INFORMATION",
    }:
        prop_status = "NEEDS_CLARIFICATION"
    elif not validation_result.get("is_valid") or material_summary.get("is_material"):
        prop_status = "NEEDS_REVIEW"
    else:
        prop_status = "GENERATED"

    proposal = JobModificationProposal(
        company_id=job.company_id,
        job_id=job.id,
        source_version_id=source_version.id,
        proposal_type=proposal_type,
        status=prop_status,
        original_work_arrangement=orig_arr,
        proposed_work_arrangement=target_arr,
        requested_changes={
            "instructions": instructions,
            "target_work_arrangement": target_arr,
            "remote_eligibility_result": remote_eval.result if remote_eval else None,
        },
        proposed_changes={
            "structured_output": proposed_dict,
            "comparison": comparison_data,
            "material_change_summary": material_summary,
        },
        provenance_data=provenance_data,
        validation_result=validation_result,
        quality_score=quality.overall_score,
        ai_provider=ai_res.provider_name,
        ai_model=ai_res.model_name,
        idempotency_key=resolved_key,
        created_by=actor_user_id,
        completed_at=datetime.now(UTC),
    )
    db.add(proposal)
    await db.flush()

    db.add(
        JobModificationAction(
            proposal_id=proposal.id,
            actor_id=actor_user_id,
            action_type="CREATED",
            previous_status=None,
            new_status=prop_status,
            comment=instructions,
            action_metadata={"source_version_number": source_version.version_number},
        )
    )
    await record_audit_event(
        db,
        action="job.modification.proposed",
        resource_type="job_modification_proposal",
        actor_user_id=actor_user_id,
        resource_id=str(proposal.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={
            "company_id": str(job.company_id),
            "job_id": str(job.id),
            "proposal_type": proposal_type,
            "status": prop_status,
            "is_material": material_summary.get("is_material"),
        },
    )
    await db.commit()
    await db.refresh(proposal)
    return proposal, False


async def accept_modification_proposal(
    db: AsyncSession,
    *,
    proposal: JobModificationProposal,
    job: Job,
    actor_user_id: uuid.UUID,
    comment: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[JobModificationProposal, JobGenerationVersion]:
    """Accept a proposal into a NEW immutable JobGenerationVersion requiring Phase 8 approval."""
    await ensure_modification_authorized(db, job.company_id)

    prev_status = proposal.status
    proposal.status = transition_proposal_status(proposal.status, "ACCEPTED_FOR_EDITING")

    proposed_dict = (proposal.proposed_changes or {}).get("structured_output") or {}
    output = AIGeneratedJobOutput.model_validate(proposed_dict)
    company_context = await get_company_context(db, job.company_id)
    validation = validate_generated_job(output, generation_input=None)
    quality = evaluate_job_quality(output, validation, company_context)

    new_version = await create_immutable_version(
        db,
        job_id=job.id,
        structured_output=output.model_dump(),
        provenance_metadata={
            "source": "ai_modification_proposal",
            "proposal_id": str(proposal.id),
            "source_version_id": str(proposal.source_version_id),
            "provenance_data": proposal.provenance_data,
        },
        provider_metadata={
            "provider": proposal.ai_provider,
            "model": proposal.ai_model,
        },
        prompt_version=PROMPT_VERSION,
        validation_result=validation.model_dump(),
        quality_score=quality.overall_score,
        created_by=actor_user_id,
    )
    db.add(
        JobQualityEvaluation(
            job_version_id=new_version.id,
            overall_score=quality.overall_score,
            criterion_scores=quality.criterion_scores,
            warnings=quality.warnings,
            improvement_suggestions=quality.improvement_suggestions,
        )
    )

    proposal.accepted_version_id = new_version.id
    job.title = output.title
    job.normalized_title = normalize_job_title(output.title)
    job.structured_data = output.model_dump()
    job.employment_type = output.employment_type
    job.work_arrangement = output.workplace_type
    job.location = output.location or job.location
    job.current_version_number = new_version.version_number
    # Must go through Phase 8 human approval — never auto-approved or auto-published
    job.status = "NEEDS_REVIEW"
    job.updated_by = actor_user_id

    db.add(
        JobModificationAction(
            proposal_id=proposal.id,
            actor_id=actor_user_id,
            action_type="ACCEPTED",
            previous_status=prev_status,
            new_status="ACCEPTED_FOR_EDITING",
            comment=comment,
            action_metadata={"accepted_version_id": str(new_version.id)},
        )
    )
    await record_audit_event(
        db,
        action="job.modification.accepted",
        resource_type="job_modification_proposal",
        actor_user_id=actor_user_id,
        resource_id=str(proposal.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={
            "job_id": str(job.id),
            "new_version_id": str(new_version.id),
            "new_version_number": new_version.version_number,
        },
    )
    await db.commit()
    await db.refresh(proposal)
    await db.refresh(new_version)
    return proposal, new_version


async def reject_or_cancel_proposal(
    db: AsyncSession,
    *,
    proposal: JobModificationProposal,
    target_status: str,  # REJECTED | CANCELLED
    actor_user_id: uuid.UUID,
    comment: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> JobModificationProposal:
    """Reject or cancel a modification proposal without modifying the job."""
    if target_status == "REJECTED" and (not comment or not comment.strip()):
        raise ModificationProposalError(
            "A rejection reason is required.", status_code=422
        )
    prev_status = proposal.status
    proposal.status = transition_proposal_status(proposal.status, target_status)

    db.add(
        JobModificationAction(
            proposal_id=proposal.id,
            actor_id=actor_user_id,
            action_type=target_status,
            previous_status=prev_status,
            new_status=target_status,
            comment=comment,
            action_metadata={},
        )
    )
    await record_audit_event(
        db,
        action=f"job.modification.{target_status.lower()}",
        resource_type="job_modification_proposal",
        actor_user_id=actor_user_id,
        resource_id=str(proposal.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={"job_id": str(proposal.job_id)},
    )
    await db.commit()
    await db.refresh(proposal)
    return proposal
