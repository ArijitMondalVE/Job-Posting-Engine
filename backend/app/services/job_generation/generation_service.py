"""Orchestration service for AI job generation, manual editing, validation, and lifecycle."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.integrations.ai.base import AIProvider
from app.integrations.ai.factory import get_ai_provider
from app.integrations.ai.schemas import AIGeneratedJobOutput, AIJobGenerationInput
from app.models.job_generation import (
    Job,
    JobGenerationRequest,
    JobGenerationVersion,
    JobQualityEvaluation,
)
from app.services.audit_service import record_audit_event
from app.services.job_generation.company_context_service import get_company_context
from app.services.job_generation.duplicate_detection_service import (
    find_potential_duplicates,
    normalize_job_title,
)
from app.services.job_generation.job_quality_service import evaluate_job_quality
from app.services.job_generation.job_validator import validate_generated_job
from app.services.job_generation.prompt_builder import (
    PROMPT_VERSION,
    build_job_generation_prompt,
)
from app.services.job_generation.skills_extraction_service import (
    extract_and_normalize_skills,
)
from app.services.job_generation.version_service import create_immutable_version


def _build_generation_input(
    *,
    company_context,
    payload: dict[str, Any],
) -> AIJobGenerationInput:
    return AIJobGenerationInput(
        company_context=company_context,
        role_title=payload["role_title"],
        department=payload.get("department"),
        employment_type=payload.get("employment_type", "FULL_TIME"),
        workplace_type=payload.get("workplace_type", "ONSITE"),
        seniority_level=payload.get("seniority_level"),
        location=payload.get("location"),
        salary_min=payload.get("salary_min"),
        salary_max=payload.get("salary_max"),
        salary_currency=payload.get("salary_currency"),
        benefits=payload.get("benefits") or [],
        skills=payload.get("skills") or [],
        responsibilities_seed=payload.get("responsibilities_seed") or [],
        qualifications_seed=payload.get("qualifications_seed") or [],
        tone=payload.get("tone", "professional"),
        target_length=payload.get("target_length", "standard"),
        additional_instructions=payload.get("additional_instructions"),
        language=payload.get("language", "en"),
    )


async def generate_job_draft(
    db: AsyncSession,
    *,
    company_id: uuid.UUID,
    payload: dict[str, Any],
    actor_user_id: uuid.UUID,
    idempotency_key: str | None = None,
    provider_override: str | None = None,
    ai_provider: AIProvider | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> dict[str, Any]:
    """Generate a new AI-drafted job with idempotency, validation, scoring, and v1 snapshot."""
    resolved_key = idempotency_key or f"gen-{uuid.uuid4().hex}"

    existing_req = (
        await db.execute(
            select(JobGenerationRequest).where(
                JobGenerationRequest.idempotency_key == resolved_key
            )
        )
    ).scalar_one_or_none()

    if existing_req is not None:
        if existing_req.company_id != company_id:
            raise ValueError("Idempotency key belongs to a different company.")
        if existing_req.job_id is not None:
            job = (
                await db.execute(select(Job).where(Job.id == existing_req.job_id))
            ).scalar_one()
            version = (
                await db.execute(
                    select(JobGenerationVersion).where(
                        JobGenerationVersion.job_id == job.id,
                        JobGenerationVersion.version_number == job.current_version_number,
                    )
                )
            ).scalar_one()
            quality = (
                await db.execute(
                    select(JobQualityEvaluation).where(
                        JobQualityEvaluation.job_version_id == version.id
                    )
                )
            ).scalar_one()
            duplicates = await find_potential_duplicates(
                db,
                company_id=company_id,
                title=job.title,
                location=job.location,
                exclude_job_id=job.id,
            )
            return {
                "job": job,
                "generation_request": existing_req,
                "version": version,
                "quality_evaluation": quality,
                "duplicate_warnings": duplicates,
                "idempotent_replay": True,
            }

    company_context = await get_company_context(db, company_id)
    generation_input = _build_generation_input(
        company_context=company_context, payload=payload
    )
    prompt_payload = build_job_generation_prompt(generation_input)
    provider = ai_provider or get_ai_provider(provider_override)

    gen_req = JobGenerationRequest(
        company_id=company_id,
        requested_by=actor_user_id,
        provider=provider.provider_name,
        model=get_settings().AI_MODEL,
        input_payload=payload,
        request_status="PROCESSING",
        idempotency_key=resolved_key,
    )
    db.add(gen_req)
    await db.flush()

    try:
        provider_response = await provider.generate_job(prompt_payload, generation_input)
    except Exception as exc:
        gen_req.request_status = "FAILED"
        gen_req.error_details = str(exc)
        gen_req.completed_at = datetime.now(UTC)
        await db.commit()
        raise

    output = provider_response.output
    output.skills = extract_and_normalize_skills(
        output.skills,
        title=output.title,
        summary=output.summary,
        responsibilities=output.responsibilities,
        qualifications=output.qualifications_seed
        if hasattr(output, "qualifications_seed")
        else output.required_qualifications,
    )

    validation = validate_generated_job(output, generation_input)
    quality = evaluate_job_quality(output, validation, company_context)

    initial_status = (
        "GENERATED"
        if validation.is_valid
        else validation.status_recommendation
    )

    job = Job(
        company_id=company_id,
        title=output.title,
        normalized_title=normalize_job_title(output.title),
        structured_data=output.model_dump(),
        employment_type=output.employment_type,
        work_arrangement=output.workplace_type,
        location=output.location or "Unspecified",
        status=initial_status,
        current_version_number=1,
        created_by=actor_user_id,
        updated_by=actor_user_id,
    )
    db.add(job)
    await db.flush()

    version = await create_immutable_version(
        db,
        job_id=job.id,
        structured_output=output.model_dump(),
        provenance_metadata={
            "source": "ai_generation",
            "company_context_fields": list(company_context.allowed_facts.keys()),
            "source_facts_used": output.source_facts_used,
            "provenance_checks": validation.provenance_checks,
        },
        provider_metadata={
            "provider": provider_response.provider_name,
            "model": provider_response.model_name,
            "input_tokens": provider_response.input_tokens,
            "output_tokens": provider_response.output_tokens,
            "total_tokens": provider_response.total_tokens,
            "latency_ms": provider_response.latency_ms,
        },
        prompt_version=PROMPT_VERSION,
        validation_result=validation.model_dump(),
        quality_score=quality.overall_score,
        created_by=actor_user_id,
    )

    quality_row = JobQualityEvaluation(
        job_version_id=version.id,
        overall_score=quality.overall_score,
        criterion_scores=quality.criterion_scores,
        warnings=quality.warnings,
        improvement_suggestions=quality.improvement_suggestions,
    )
    db.add(quality_row)

    gen_req.job_id = job.id
    gen_req.model = provider_response.model_name
    gen_req.request_status = "COMPLETED"
    gen_req.completed_at = datetime.now(UTC)

    await record_audit_event(
        db,
        action="job.generated",
        resource_type="job",
        actor_user_id=actor_user_id,
        resource_id=str(job.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={
            "company_id": str(company_id),
            "provider": provider_response.provider_name,
            "model": provider_response.model_name,
            "quality_score": quality.overall_score,
            "status": job.status,
        },
    )

    await db.commit()
    await db.refresh(job)
    await db.refresh(gen_req)
    await db.refresh(version)
    await db.refresh(quality_row)

    duplicates = await find_potential_duplicates(
        db,
        company_id=company_id,
        title=job.title,
        location=job.location,
        exclude_job_id=job.id,
    )

    return {
        "job": job,
        "generation_request": gen_req,
        "version": version,
        "quality_evaluation": quality_row,
        "duplicate_warnings": duplicates,
        "idempotent_replay": False,
    }


async def regenerate_job(
    db: AsyncSession,
    *,
    job: Job,
    payload: dict[str, Any],
    actor_user_id: uuid.UUID,
    provider_override: str | None = None,
    ai_provider: AIProvider | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> dict[str, Any]:
    """Regenerate an existing job, appending a new immutable version."""
    company_context = await get_company_context(db, job.company_id)
    merged_payload = {
        "role_title": payload.get("role_title") or job.title,
        "department": payload.get("department"),
        "employment_type": payload.get("employment_type") or job.employment_type,
        "workplace_type": payload.get("workplace_type") or job.work_arrangement,
        "seniority_level": payload.get("seniority_level"),
        "location": payload.get("location") or job.location,
        "salary_min": payload.get("salary_min"),
        "salary_max": payload.get("salary_max"),
        "salary_currency": payload.get("salary_currency"),
        "benefits": payload.get("benefits") or [],
        "skills": payload.get("skills") or job.structured_data.get("skills", []),
        "responsibilities_seed": payload.get("responsibilities_seed") or [],
        "qualifications_seed": payload.get("qualifications_seed") or [],
        "tone": payload.get("tone", "professional"),
        "target_length": payload.get("target_length", "standard"),
        "additional_instructions": payload.get("additional_instructions"),
        "language": payload.get("language", "en"),
    }

    generation_input = _build_generation_input(
        company_context=company_context, payload=merged_payload
    )
    prompt_payload = build_job_generation_prompt(generation_input)
    provider = ai_provider or get_ai_provider(provider_override)

    gen_req = JobGenerationRequest(
        company_id=job.company_id,
        job_id=job.id,
        requested_by=actor_user_id,
        provider=provider.provider_name,
        model=get_settings().AI_MODEL,
        input_payload=merged_payload,
        request_status="PROCESSING",
        idempotency_key=f"regen-{job.id}-{uuid.uuid4().hex[:12]}",
    )
    db.add(gen_req)
    await db.flush()

    provider_response = await provider.generate_job(prompt_payload, generation_input)
    output = provider_response.output
    output.skills = extract_and_normalize_skills(
        output.skills,
        title=output.title,
        summary=output.summary,
        responsibilities=output.responsibilities,
        qualifications=output.required_qualifications,
    )

    validation = validate_generated_job(output, generation_input)
    quality = evaluate_job_quality(output, validation, company_context)

    version = await create_immutable_version(
        db,
        job_id=job.id,
        structured_output=output.model_dump(),
        provenance_metadata={
            "source": "ai_regeneration",
            "company_context_fields": list(company_context.allowed_facts.keys()),
            "source_facts_used": output.source_facts_used,
            "provenance_checks": validation.provenance_checks,
        },
        provider_metadata={
            "provider": provider_response.provider_name,
            "model": provider_response.model_name,
            "input_tokens": provider_response.input_tokens,
            "output_tokens": provider_response.output_tokens,
            "total_tokens": provider_response.total_tokens,
            "latency_ms": provider_response.latency_ms,
        },
        prompt_version=PROMPT_VERSION,
        validation_result=validation.model_dump(),
        quality_score=quality.overall_score,
        created_by=actor_user_id,
    )

    quality_row = JobQualityEvaluation(
        job_version_id=version.id,
        overall_score=quality.overall_score,
        criterion_scores=quality.criterion_scores,
        warnings=quality.warnings,
        improvement_suggestions=quality.improvement_suggestions,
    )
    db.add(quality_row)

    job.title = output.title
    job.normalized_title = normalize_job_title(output.title)
    job.structured_data = output.model_dump()
    job.employment_type = output.employment_type
    job.work_arrangement = output.workplace_type
    job.location = output.location or job.location
    job.current_version_number = version.version_number
    job.status = "GENERATED" if validation.is_valid else validation.status_recommendation
    job.updated_by = actor_user_id

    gen_req.model = provider_response.model_name
    gen_req.request_status = "COMPLETED"
    gen_req.completed_at = datetime.now(UTC)

    await record_audit_event(
        db,
        action="job.regenerated",
        resource_type="job",
        actor_user_id=actor_user_id,
        resource_id=str(job.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={
            "version_number": version.version_number,
            "quality_score": quality.overall_score,
        },
    )

    await db.commit()
    await db.refresh(job)
    await db.refresh(gen_req)
    await db.refresh(version)
    await db.refresh(quality_row)

    return {
        "job": job,
        "generation_request": gen_req,
        "version": version,
        "quality_evaluation": quality_row,
        "duplicate_warnings": [],
        "idempotent_replay": False,
    }


async def update_job_manually(
    db: AsyncSession,
    *,
    job: Job,
    updates: dict[str, Any],
    actor_user_id: uuid.UUID,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[Job, JobGenerationVersion, JobQualityEvaluation]:
    """Apply manual structured edits by appending a new immutable version."""
    if job.status == "ARCHIVED":
        raise ValueError("Archived jobs cannot be edited.")

    merged = dict(job.structured_data or {})
    for key, val in updates.items():
        if val is not None:
            merged[key] = val

    if "work_arrangement" in updates and updates["work_arrangement"] is not None:
        merged["workplace_type"] = updates["work_arrangement"]

    output = AIGeneratedJobOutput.model_validate(merged)
    output.skills = extract_and_normalize_skills(
        output.skills,
        title=output.title,
        summary=output.summary,
        responsibilities=output.responsibilities,
        qualifications=output.required_qualifications,
    )

    company_context = await get_company_context(db, job.company_id)
    validation = validate_generated_job(output, generation_input=None)
    quality = evaluate_job_quality(output, validation, company_context)

    version = await create_immutable_version(
        db,
        job_id=job.id,
        structured_output=output.model_dump(),
        provenance_metadata={"source": "manual_edit"},
        provider_metadata={"provider": "manual", "model": "human-editor"},
        prompt_version=PROMPT_VERSION,
        validation_result=validation.model_dump(),
        quality_score=quality.overall_score,
        created_by=actor_user_id,
    )

    quality_row = JobQualityEvaluation(
        job_version_id=version.id,
        overall_score=quality.overall_score,
        criterion_scores=quality.criterion_scores,
        warnings=quality.warnings,
        improvement_suggestions=quality.improvement_suggestions,
    )
    db.add(quality_row)

    job.title = output.title
    job.normalized_title = normalize_job_title(output.title)
    job.structured_data = output.model_dump()
    job.employment_type = output.employment_type
    job.work_arrangement = output.workplace_type
    job.location = output.location or job.location
    job.current_version_number = version.version_number
    job.status = "DRAFT" if not validation.is_valid else "NEEDS_REVIEW"
    job.updated_by = actor_user_id

    await record_audit_event(
        db,
        action="job.edited_manually",
        resource_type="job",
        actor_user_id=actor_user_id,
        resource_id=str(job.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={"version_number": version.version_number},
    )

    await db.commit()
    await db.refresh(job)
    await db.refresh(version)
    await db.refresh(quality_row)
    return job, version, quality_row


async def validate_job_record(
    db: AsyncSession,
    *,
    job: Job,
    actor_user_id: uuid.UUID,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[Job, dict[str, Any], JobQualityEvaluation]:
    """Re-run deterministic validation and quality scoring on the latest version."""
    version = (
        await db.execute(
            select(JobGenerationVersion).where(
                JobGenerationVersion.job_id == job.id,
                JobGenerationVersion.version_number == job.current_version_number,
            )
        )
    ).scalar_one_or_none()

    output = AIGeneratedJobOutput.model_validate(job.structured_data)
    company_context = await get_company_context(db, job.company_id)
    validation = validate_generated_job(output, generation_input=None)
    quality = evaluate_job_quality(output, validation, company_context)

    job.status = validation.status_recommendation
    job.updated_by = actor_user_id

    if version is not None:
        version.validation_result = validation.model_dump()
        version.quality_score = quality.overall_score
        quality_row = (
            await db.execute(
                select(JobQualityEvaluation).where(
                    JobQualityEvaluation.job_version_id == version.id
                )
            )
        ).scalar_one_or_none()
        if quality_row is None:
            quality_row = JobQualityEvaluation(
                job_version_id=version.id,
                overall_score=quality.overall_score,
                criterion_scores=quality.criterion_scores,
                warnings=quality.warnings,
                improvement_suggestions=quality.improvement_suggestions,
            )
            db.add(quality_row)
        else:
            quality_row.overall_score = quality.overall_score
            quality_row.criterion_scores = quality.criterion_scores
            quality_row.warnings = quality.warnings
            quality_row.improvement_suggestions = quality.improvement_suggestions
    else:
        quality_row = JobQualityEvaluation(
            job_version_id=uuid.uuid4(),
            overall_score=quality.overall_score,
            criterion_scores=quality.criterion_scores,
            warnings=quality.warnings,
            improvement_suggestions=quality.improvement_suggestions,
        )

    await record_audit_event(
        db,
        action="job.validated",
        resource_type="job",
        actor_user_id=actor_user_id,
        resource_id=str(job.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={
            "status": job.status,
            "is_valid": validation.is_valid,
            "quality_score": quality.overall_score,
        },
    )

    await db.commit()
    await db.refresh(job)
    return job, validation.model_dump(), quality_row


async def archive_job_record(
    db: AsyncSession,
    *,
    job: Job,
    actor_user_id: uuid.UUID,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> Job:
    """Archive a job without deleting immutable history."""
    job.status = "ARCHIVED"
    job.updated_by = actor_user_id

    await record_audit_event(
        db,
        action="job.archived",
        resource_type="job",
        actor_user_id=actor_user_id,
        resource_id=str(job.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={"company_id": str(job.company_id)},
    )
    await db.commit()
    await db.refresh(job)
    return job


async def list_jobs_paginated(
    db: AsyncSession,
    *,
    company_id: uuid.UUID | None = None,
    accessible_company_ids: list[uuid.UUID] | None = None,
    status: str | None = None,
    search: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[Job], int]:
    """List jobs with tenant scoping and optional filters."""
    stmt = select(Job)
    count_stmt = select(func.count(Job.id))

    if company_id is not None:
        stmt = stmt.where(Job.company_id == company_id)
        count_stmt = count_stmt.where(Job.company_id == company_id)
    elif accessible_company_ids is not None:
        stmt = stmt.where(Job.company_id.in_(accessible_company_ids))
        count_stmt = count_stmt.where(Job.company_id.in_(accessible_company_ids))

    if status:
        stmt = stmt.where(Job.status == status)
        count_stmt = count_stmt.where(Job.status == status)

    if search:
        pattern = f"%{search.strip().lower()}%"
        stmt = stmt.where(Job.normalized_title.like(pattern))
        count_stmt = count_stmt.where(Job.normalized_title.like(pattern))

    total = (await db.execute(count_stmt)).scalar_one()
    items = (
        await db.execute(
            stmt.order_by(Job.updated_at.desc()).limit(limit).offset(offset)
        )
    ).scalars().all()
    return list(items), int(total)
