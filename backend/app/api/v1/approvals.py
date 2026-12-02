"""FastAPI router for Job Approval workflow endpoints."""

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
from app.models.job_generation import Job
from app.models.publishing import JobApproval
from app.models.user import User
from app.schemas.publishing import (
    ApprovalDecisionRequest,
    AssignReviewerRequest,
    JobApprovalActionOut,
    JobApprovalListResponse,
    JobApprovalOut,
    SubmitApprovalRequest,
    WithdrawApprovalRequest,
)
from app.services.auth_service import extract_user_rbac
from app.services.publishing.approval_service import (
    ApprovalError,
    assign_approval_reviewer,
    decide_approval,
    list_approval_history,
    list_approvals_paginated,
    submit_job_for_approval,
    withdraw_approval,
)
from app.services.publishing.lifecycle_service import InvalidJobTransitionError

router = APIRouter(tags=["job-approvals"])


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


async def _get_scoped_approval(
    db: AsyncSession, approval_id: uuid.UUID, user: User
) -> JobApproval:
    approval = (
        await db.execute(select(JobApproval).where(JobApproval.id == approval_id))
    ).scalar_one_or_none()
    if approval is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found"
        )
    enforce_company_scope(user, approval.company_id)
    return approval


@router.post(
    "/jobs/{job_id}/submit-approval",
    response_model=JobApprovalOut,
    status_code=status.HTTP_201_CREATED,
)
async def submit_approval_endpoint(
    job_id: uuid.UUID,
    payload: SubmitApprovalRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.approvals.submit"))],
) -> JobApprovalOut:
    verify_csrf_if_cookie_auth(request)
    job = await _get_scoped_job(db, job_id, current_user)
    ip, ua = _client_info(request)
    try:
        approval = await submit_job_for_approval(
            db,
            job=job,
            actor_user_id=current_user.id,
            version_number=payload.version_number,
            submission_note=payload.submission_note,
            assigned_reviewer_id=payload.assigned_reviewer_id,
            ip_address=ip,
            user_agent=ua,
        )
    except ApprovalError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except InvalidJobTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return JobApprovalOut.model_validate(approval)


@router.get("/jobs/{job_id}/approvals", response_model=list[JobApprovalOut])
async def list_job_approvals_endpoint(
    job_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.approvals.read"))],
) -> list[JobApprovalOut]:
    await _get_scoped_job(db, job_id, current_user)
    items, _ = await list_approvals_paginated(db, job_id=job_id, limit=100, offset=0)
    return [JobApprovalOut.model_validate(item) for item in items]


@router.get("/approvals", response_model=JobApprovalListResponse)
async def list_approvals_endpoint(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.approvals.read"))],
    company_id: Annotated[uuid.UUID | None, Query()] = None,
    approval_status: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> JobApprovalListResponse:
    roles, _, accessible_company_ids = extract_user_rbac(current_user)
    is_global = current_user.is_superuser or any(
        r in roles for r in ("SUPER_ADMIN", "OPERATIONS_MANAGER", "JOB_MANAGER")
    )
    if company_id is not None:
        enforce_company_scope(current_user, company_id)

    items, total = await list_approvals_paginated(
        db,
        company_id=company_id,
        accessible_company_ids=None if is_global else accessible_company_ids,
        approval_status=approval_status,
        limit=limit,
        offset=offset,
    )
    return JobApprovalListResponse(
        items=[JobApprovalOut.model_validate(i) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/approvals/{approval_id}", response_model=JobApprovalOut)
async def get_approval_endpoint(
    approval_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.approvals.read"))],
) -> JobApprovalOut:
    approval = await _get_scoped_approval(db, approval_id, current_user)
    return JobApprovalOut.model_validate(approval)


@router.post("/approvals/{approval_id}/assign", response_model=JobApprovalOut)
async def assign_approval_endpoint(
    approval_id: uuid.UUID,
    payload: AssignReviewerRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.approvals.assign"))],
) -> JobApprovalOut:
    verify_csrf_if_cookie_auth(request)
    approval = await _get_scoped_approval(db, approval_id, current_user)
    ip, ua = _client_info(request)
    try:
        updated = await assign_approval_reviewer(
            db,
            approval=approval,
            reviewer_id=payload.reviewer_id,
            actor_user_id=current_user.id,
            ip_address=ip,
            user_agent=ua,
        )
    except ApprovalError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return JobApprovalOut.model_validate(updated)


@router.post("/approvals/{approval_id}/approve", response_model=JobApprovalOut)
async def approve_approval_endpoint(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.approvals.approve"))],
) -> JobApprovalOut:
    verify_csrf_if_cookie_auth(request)
    approval = await _get_scoped_approval(db, approval_id, current_user)
    job = await _get_scoped_job(db, approval.job_id, current_user)
    ip, ua = _client_info(request)
    try:
        updated = await decide_approval(
            db,
            approval=approval,
            job=job,
            decision="APPROVED",
            actor_user_id=current_user.id,
            comment=payload.comment,
            ip_address=ip,
            user_agent=ua,
        )
    except ApprovalError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except InvalidJobTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return JobApprovalOut.model_validate(updated)


@router.post("/approvals/{approval_id}/reject", response_model=JobApprovalOut)
async def reject_approval_endpoint(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.approvals.reject"))],
) -> JobApprovalOut:
    verify_csrf_if_cookie_auth(request)
    approval = await _get_scoped_approval(db, approval_id, current_user)
    job = await _get_scoped_job(db, approval.job_id, current_user)
    ip, ua = _client_info(request)
    try:
        updated = await decide_approval(
            db,
            approval=approval,
            job=job,
            decision="REJECTED",
            actor_user_id=current_user.id,
            comment=payload.comment,
            ip_address=ip,
            user_agent=ua,
        )
    except ApprovalError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except InvalidJobTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return JobApprovalOut.model_validate(updated)


@router.post("/approvals/{approval_id}/request-changes", response_model=JobApprovalOut)
async def request_changes_endpoint(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("jobs.approvals.request_changes"))
    ],
) -> JobApprovalOut:
    verify_csrf_if_cookie_auth(request)
    approval = await _get_scoped_approval(db, approval_id, current_user)
    job = await _get_scoped_job(db, approval.job_id, current_user)
    ip, ua = _client_info(request)
    try:
        updated = await decide_approval(
            db,
            approval=approval,
            job=job,
            decision="CHANGES_REQUESTED",
            actor_user_id=current_user.id,
            comment=payload.comment,
            ip_address=ip,
            user_agent=ua,
        )
    except ApprovalError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except InvalidJobTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return JobApprovalOut.model_validate(updated)


@router.post("/approvals/{approval_id}/withdraw", response_model=JobApprovalOut)
async def withdraw_approval_endpoint(
    approval_id: uuid.UUID,
    payload: WithdrawApprovalRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.approvals.submit"))],
) -> JobApprovalOut:
    verify_csrf_if_cookie_auth(request)
    approval = await _get_scoped_approval(db, approval_id, current_user)
    job = await _get_scoped_job(db, approval.job_id, current_user)
    ip, ua = _client_info(request)
    try:
        updated = await withdraw_approval(
            db,
            approval=approval,
            job=job,
            actor_user_id=current_user.id,
            comment=payload.comment,
            ip_address=ip,
            user_agent=ua,
        )
    except ApprovalError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except InvalidJobTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return JobApprovalOut.model_validate(updated)


@router.get("/approvals/{approval_id}/history", response_model=list[JobApprovalActionOut])
async def get_approval_history_endpoint(
    approval_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.approvals.read"))],
) -> list[JobApprovalActionOut]:
    await _get_scoped_approval(db, approval_id, current_user)
    actions = await list_approval_history(db, approval_id)
    return [JobApprovalActionOut.model_validate(a) for a in actions]
