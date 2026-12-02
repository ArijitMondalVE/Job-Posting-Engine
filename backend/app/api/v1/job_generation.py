"""FastAPI router for AI Job Generation & Job Lifecycle endpoints."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    enforce_company_scope,
    require_permissions,
    verify_csrf_if_cookie_auth,
)
from app.database.session import get_db
from app.integrations.ai.exceptions import (
    AIPromptBudgetExceededError,
    AIProviderError,
)
from app.models.job_generation import (
    Job,
    JobGenerationRequest,
    JobQualityEvaluation,
)
from app.models.user import User
from app.schemas.job_generation import (
    JobDetailResponse,
    JobDuplicateCheckRequest,
    JobGenerateRequest,
    JobGenerateResponse,
    JobGenerationRequestOut,
    JobGenerationVersionOut,
    JobListResponse,
    JobManualUpdateRequest,
    JobOut,
    JobQualityEvaluationOut,
    JobRegenerateRequest,
    JobValidationResponse,
)
from app.services.auth_service import extract_user_rbac
from app.services.job_generation.duplicate_detection_service import (
    find_potential_duplicates,
)
from app.services.job_generation.generation_service import (
    archive_job_record,
    generate_job_draft,
    list_jobs_paginated,
    regenerate_job,
    update_job_manually,
    validate_job_record,
)
from app.services.job_generation.version_service import (
    diff_job_versions,
    get_job_version,
    list_job_versions,
)

router = APIRouter(tags=["job-generation"])


def _client_info(request: Request) -> tuple[str | None, str | None]:
    ip = request.client.host if request.client else None
    ua = request.headers.get("User-Agent")
    return ip, ua


async def _get_scoped_job(
    db: AsyncSession, job_id: uuid.UUID, user: User
) -> Job:
    job = (await db.execute(select(Job).where(Job.id == job_id))).scalar_one_or_none()
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Job not found"
        )
    enforce_company_scope(user, job.company_id)
    return job


@router.post(
    "/job-generation/generate",
    response_model=JobGenerateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def generate_job_endpoint(
    payload: JobGenerateRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("jobs.create", "jobs.generate"))
    ],
) -> JobGenerateResponse:
    verify_csrf_if_cookie_auth(request)
    enforce_company_scope(current_user, payload.company_id)
    ip, ua = _client_info(request)
    try:
        result = await generate_job_draft(
            db,
            company_id=payload.company_id,
            payload=payload.model_dump(mode="json"),
            actor_user_id=current_user.id,
            idempotency_key=payload.idempotency_key,
            provider_override=payload.provider,
            ip_address=ip,
            user_agent=ua,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except AIPromptBudgetExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    except AIProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
        ) from exc

    return JobGenerateResponse(**result)


@router.get(
    "/job-generation/requests/{request_id}",
    response_model=JobGenerationRequestOut,
)
async def get_generation_request_endpoint(
    request_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.read"))],
) -> JobGenerationRequestOut:
    gen_req = (
        await db.execute(
            select(JobGenerationRequest).where(JobGenerationRequest.id == request_id)
        )
    ).scalar_one_or_none()
    if gen_req is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Generation request not found",
        )
    enforce_company_scope(current_user, gen_req.company_id)
    return JobGenerationRequestOut.model_validate(gen_req)


@router.post(
    "/jobs/{job_id}/regenerate",
    response_model=JobGenerateResponse,
)
async def regenerate_job_endpoint(
    job_id: uuid.UUID,
    payload: JobRegenerateRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("jobs.regenerate"))
    ],
) -> JobGenerateResponse:
    verify_csrf_if_cookie_auth(request)
    job = await _get_scoped_job(db, job_id, current_user)
    if job.status == "ARCHIVED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Archived jobs cannot be regenerated",
        )
    ip, ua = _client_info(request)
    try:
        result = await regenerate_job(
            db,
            job=job,
            payload=payload.model_dump(mode="json", exclude_none=True),
            actor_user_id=current_user.id,
            provider_override=payload.provider,
            ip_address=ip,
            user_agent=ua,
        )
    except AIProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
        ) from exc
    return JobGenerateResponse(**result)


@router.get("/jobs", response_model=JobListResponse)
async def list_jobs_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.read"))],
    company_id: Annotated[uuid.UUID | None, Query()] = None,
    job_status: Annotated[str | None, Query(alias="status")] = None,
    search: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> JobListResponse:
    roles, _, accessible_company_ids = extract_user_rbac(current_user)
    is_global = current_user.is_superuser or any(
        r in roles for r in ("SUPER_ADMIN", "OPERATIONS_MANAGER", "JOB_MANAGER")
    )

    if company_id is not None:
        enforce_company_scope(current_user, company_id)

    items, total = await list_jobs_paginated(
        db,
        company_id=company_id,
        accessible_company_ids=None if is_global else accessible_company_ids,
        status=job_status,
        search=search,
        limit=limit,
        offset=offset,
    )
    return JobListResponse(
        items=[JobOut.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/jobs/{job_id}", response_model=JobDetailResponse)
async def get_job_detail_endpoint(
    job_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.read"))],
) -> JobDetailResponse:
    job = await _get_scoped_job(db, job_id, current_user)
    version = await get_job_version(db, job.id, job.current_version_number)
    quality = None
    if version is not None:
        quality = (
            await db.execute(
                select(JobQualityEvaluation).where(
                    JobQualityEvaluation.job_version_id == version.id
                )
            )
        ).scalar_one_or_none()
    return JobDetailResponse(
        job=JobOut.model_validate(job),
        current_version=(
            JobGenerationVersionOut.model_validate(version) if version else None
        ),
        quality_evaluation=(
            JobQualityEvaluationOut.model_validate(quality) if quality else None
        ),
    )


@router.patch("/jobs/{job_id}", response_model=JobDetailResponse)
async def update_job_endpoint(
    job_id: uuid.UUID,
    payload: JobManualUpdateRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.update"))],
) -> JobDetailResponse:
    verify_csrf_if_cookie_auth(request)
    job = await _get_scoped_job(db, job_id, current_user)
    ip, ua = _client_info(request)
    try:
        updated_job, version, quality = await update_job_manually(
            db,
            job=job,
            updates=payload.model_dump(exclude_unset=True),
            actor_user_id=current_user.id,
            ip_address=ip,
            user_agent=ua,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc

    return JobDetailResponse(
        job=JobOut.model_validate(updated_job),
        current_version=JobGenerationVersionOut.model_validate(version),
        quality_evaluation=JobQualityEvaluationOut.model_validate(quality),
    )


@router.post("/jobs/{job_id}/validate", response_model=JobValidationResponse)
async def validate_job_endpoint(
    job_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.validate"))],
) -> JobValidationResponse:
    verify_csrf_if_cookie_auth(request)
    job = await _get_scoped_job(db, job_id, current_user)
    ip, ua = _client_info(request)
    updated_job, validation_result, quality = await validate_job_record(
        db,
        job=job,
        actor_user_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return JobValidationResponse(
        job=JobOut.model_validate(updated_job),
        validation_result=validation_result,
        quality_evaluation=JobQualityEvaluationOut.model_validate(quality),
    )


@router.post("/jobs/{job_id}/archive", response_model=JobOut)
async def archive_job_endpoint(
    job_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.archive"))],
) -> JobOut:
    verify_csrf_if_cookie_auth(request)
    job = await _get_scoped_job(db, job_id, current_user)
    ip, ua = _client_info(request)
    archived = await archive_job_record(
        db,
        job=job,
        actor_user_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return JobOut.model_validate(archived)


@router.get("/jobs/{job_id}/versions", response_model=list[JobGenerationVersionOut])
async def list_job_versions_endpoint(
    job_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("jobs.versions.read"))
    ],
) -> list[JobGenerationVersionOut]:
    await _get_scoped_job(db, job_id, current_user)
    versions = await list_job_versions(db, job_id)
    return [JobGenerationVersionOut.model_validate(v) for v in versions]


@router.get("/jobs/{job_id}/versions/diff")
async def diff_job_versions_endpoint(
    job_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("jobs.versions.read"))
    ],
    from_version: Annotated[int, Query(ge=1)],
    to_version: Annotated[int, Query(ge=1)],
) -> dict:
    await _get_scoped_job(db, job_id, current_user)
    v1 = await get_job_version(db, job_id, from_version)
    v2 = await get_job_version(db, job_id, to_version)
    if v1 is None or v2 is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requested version not found",
        )
    return diff_job_versions(v1, v2)


@router.get(
    "/jobs/{job_id}/versions/{version_number}",
    response_model=JobGenerationVersionOut,
)
async def get_job_version_endpoint(
    job_id: uuid.UUID,
    version_number: int,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("jobs.versions.read"))
    ],
) -> JobGenerationVersionOut:
    await _get_scoped_job(db, job_id, current_user)
    version = await get_job_version(db, job_id, version_number)
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job version not found",
        )
    return JobGenerationVersionOut.model_validate(version)


@router.get("/jobs/{job_id}/quality", response_model=JobQualityEvaluationOut)
async def get_job_quality_endpoint(
    job_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("jobs.quality.read"))
    ],
) -> JobQualityEvaluationOut:
    job = await _get_scoped_job(db, job_id, current_user)
    version = await get_job_version(db, job.id, job.current_version_number)
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Current job version not found",
        )
    quality = (
        await db.execute(
            select(JobQualityEvaluation).where(
                JobQualityEvaluation.job_version_id == version.id
            )
        )
    ).scalar_one_or_none()
    if quality is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quality evaluation not found",
        )
    return JobQualityEvaluationOut.model_validate(quality)


@router.post("/jobs/{job_id}/duplicate-check")
async def duplicate_check_endpoint(
    job_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.read"))],
    payload: JobDuplicateCheckRequest | None = None,
) -> dict:
    verify_csrf_if_cookie_auth(request)
    job = await _get_scoped_job(db, job_id, current_user)
    matches = await find_potential_duplicates(
        db,
        company_id=job.company_id,
        title=(payload.title if payload and payload.title else job.title),
        location=(payload.location if payload and payload.location else job.location),
        exclude_job_id=job.id,
    )
    return {
        "job_id": str(job.id),
        "company_id": str(job.company_id),
        "has_potential_duplicates": len(matches) > 0,
        "matches": matches,
    }
