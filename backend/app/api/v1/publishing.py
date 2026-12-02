"""FastAPI router for Controlled Job Publishing & Reconciliation endpoints."""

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
from app.models.job_generation import Job, JobGenerationVersion
from app.models.publishing import (
    JobPublishingAttempt,
    JobPublishingEvent,
    JobPublishingRequest,
)
from app.models.user import User
from app.schemas.publishing import (
    CreatePublishingRequestPayload,
    ExpireJobRequestPayload,
    JobPublishingAttemptOut,
    JobPublishingEventOut,
    JobPublishingExecuteResponse,
    JobPublishingRequestListResponse,
    JobPublishingRequestOut,
    JobPublishingStatusResponse,
    PublishingEligibilityOut,
    PublishingEligibilityRequest,
)
from app.services.auth_service import extract_user_rbac
from app.services.publishing.eligibility_service import (
    evaluate_job_publishing_eligibility,
)
from app.services.publishing.publishing_service import (
    PublishingError,
    create_and_execute_publishing_request,
    expire_published_job,
    list_publishing_requests_paginated,
)
from app.services.publishing.reconciliation_service import (
    reconcile_publishing_request,
)

router = APIRouter(tags=["job-publishing"])


def _client_info(request: Request) -> tuple[str | None, str | None]:
    return (
        request.client.host if request.client else None,
        request.headers.get("User-Agent"),
    )


async def _get_scoped_job(db: AsyncSession, job_id: uuid.UUID, user: User) -> Job:
    job = (await db.execute(select(Job).where(Job.id == job_id))).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    enforce_company_scope(user, job.company_id)
    return job


@router.post(
    "/jobs/{job_id}/publishing-eligibility",
    response_model=PublishingEligibilityOut,
)
async def evaluate_publishing_eligibility_endpoint(
    job_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.publishing.read"))],
    payload: PublishingEligibilityRequest | None = None,
) -> PublishingEligibilityOut:
    verify_csrf_if_cookie_auth(request)
    job = await _get_scoped_job(db, job_id, current_user)
    ver_num = payload.version_number if payload and payload.version_number else job.current_version_number
    version = (
        await db.execute(
            select(JobGenerationVersion).where(
                JobGenerationVersion.job_id == job.id,
                JobGenerationVersion.version_number == ver_num,
            )
        )
    ).scalar_one_or_none()
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Job version not found"
        )
    evaluation = await evaluate_job_publishing_eligibility(
        db,
        job=job,
        version=version,
        actor_user_id=current_user.id,
        target_provider=payload.target_provider if payload else None,
    )
    return PublishingEligibilityOut.model_validate(evaluation)


@router.post(
    "/jobs/{job_id}/publishing-requests",
    response_model=JobPublishingExecuteResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_publishing_request_endpoint(
    job_id: uuid.UUID,
    payload: CreatePublishingRequestPayload,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.publishing.request"))],
) -> JobPublishingExecuteResponse:
    verify_csrf_if_cookie_auth(request)
    job = await _get_scoped_job(db, job_id, current_user)
    ip, ua = _client_info(request)
    try:
        pub_req, replay = await create_and_execute_publishing_request(
            db,
            job=job,
            actor_user_id=current_user.id,
            version_number=payload.version_number,
            operation=payload.operation,
            confirmed_by_user=payload.confirmed_by_user,
            idempotency_key=payload.idempotency_key,
            provider_override=payload.provider,
            ip_address=ip,
            user_agent=ua,
        )
    except PublishingError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return JobPublishingExecuteResponse(
        publishing_request=JobPublishingRequestOut.model_validate(pub_req),
        idempotent_replay=replay,
    )


@router.get("/publishing/requests", response_model=JobPublishingRequestListResponse)
async def list_publishing_requests_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.publishing.read"))],
    company_id: Annotated[uuid.UUID | None, Query()] = None,
    request_status: Annotated[str | None, Query(alias="status")] = None,
    job_id: Annotated[uuid.UUID | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> JobPublishingRequestListResponse:
    roles, _, accessible_company_ids = extract_user_rbac(current_user)
    is_global = current_user.is_superuser or any(
        r in roles for r in ("SUPER_ADMIN", "OPERATIONS_MANAGER", "JOB_MANAGER")
    )
    if company_id is not None:
        enforce_company_scope(current_user, company_id)

    items, total = await list_publishing_requests_paginated(
        db,
        company_id=company_id,
        accessible_company_ids=None if is_global else accessible_company_ids,
        request_status=request_status,
        job_id=job_id,
        limit=limit,
        offset=offset,
    )
    return JobPublishingRequestListResponse(
        items=[JobPublishingRequestOut.model_validate(i) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/publishing/requests/{request_id}",
    response_model=JobPublishingRequestOut,
)
async def get_publishing_request_endpoint(
    request_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.publishing.read"))],
) -> JobPublishingRequestOut:
    pub_req = (
        await db.execute(
            select(JobPublishingRequest).where(JobPublishingRequest.id == request_id)
        )
    ).scalar_one_or_none()
    if pub_req is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Publishing request not found",
        )
    enforce_company_scope(current_user, pub_req.company_id)
    return JobPublishingRequestOut.model_validate(pub_req)


@router.get(
    "/jobs/{job_id}/publishing-status",
    response_model=JobPublishingStatusResponse,
)
async def get_job_publishing_status_endpoint(
    job_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.publishing.read"))],
) -> JobPublishingStatusResponse:
    job = await _get_scoped_job(db, job_id, current_user)
    latest_req = (
        await db.execute(
            select(JobPublishingRequest)
            .where(JobPublishingRequest.job_id == job.id)
            .order_by(JobPublishingRequest.requested_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    attempts = []
    events = []
    if latest_req is not None:
        attempts = list(
            (
                await db.execute(
                    select(JobPublishingAttempt)
                    .where(JobPublishingAttempt.publishing_request_id == latest_req.id)
                    .order_by(JobPublishingAttempt.attempt_number.asc())
                )
            )
            .scalars()
            .all()
        )
        events = list(
            (
                await db.execute(
                    select(JobPublishingEvent)
                    .where(JobPublishingEvent.publishing_request_id == latest_req.id)
                    .order_by(JobPublishingEvent.created_at.asc())
                )
            )
            .scalars()
            .all()
        )

    return JobPublishingStatusResponse(
        job_id=job.id,
        job_status=job.status,
        current_version_number=job.current_version_number,
        latest_request=(
            JobPublishingRequestOut.model_validate(latest_req) if latest_req else None
        ),
        attempts=[JobPublishingAttemptOut.model_validate(a) for a in attempts],
        events=[JobPublishingEventOut.model_validate(e) for e in events],
    )


@router.post(
    "/publishing/requests/{request_id}/reconcile",
    response_model=JobPublishingRequestOut,
)
async def reconcile_publishing_request_endpoint(
    request_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.publishing.reconcile"))],
) -> JobPublishingRequestOut:
    verify_csrf_if_cookie_auth(request)
    pub_req = (
        await db.execute(
            select(JobPublishingRequest).where(JobPublishingRequest.id == request_id)
        )
    ).scalar_one_or_none()
    if pub_req is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Publishing request not found",
        )
    enforce_company_scope(current_user, pub_req.company_id)
    ip, ua = _client_info(request)
    updated = await reconcile_publishing_request(
        db,
        publishing_request=pub_req,
        actor_user_id=current_user.id,
        ip_address=ip,
        user_agent=ua,
    )
    return JobPublishingRequestOut.model_validate(updated)


@router.post("/jobs/{job_id}/expire", response_model=JobPublishingRequestOut)
async def expire_job_endpoint(
    job_id: uuid.UUID,
    payload: ExpireJobRequestPayload,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.publishing.expire"))],
) -> JobPublishingRequestOut:
    verify_csrf_if_cookie_auth(request)
    job = await _get_scoped_job(db, job_id, current_user)
    ip, ua = _client_info(request)
    try:
        pub_req = await expire_published_job(
            db,
            job=job,
            actor_user_id=current_user.id,
            reason=payload.reason,
            provider_override=payload.provider,
            ip_address=ip,
            user_agent=ua,
        )
    except PublishingError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return JobPublishingRequestOut.model_validate(pub_req)
