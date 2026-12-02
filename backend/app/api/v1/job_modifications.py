"""FastAPI router for AI Job Modification, Remote/Hybrid Eligibility & Version Comparison."""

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
from app.models.job_modification import (
    JobModificationAction,
    JobModificationProposal,
    RemoteEligibilityEvaluation,
)
from app.models.user import User
from app.schemas.job_modification import (
    CreateModificationRequest,
    EvaluateRemoteEligibilityRequest,
    JobModificationAcceptResponse,
    JobModificationActionOut,
    JobModificationCreateResponse,
    JobModificationProposalOut,
    JobVersionComparisonOut,
    OptimizeJobRequest,
    ProposalDecisionRequest,
    RegenerateModificationRequest,
    RemoteEligibilityEvaluationOut,
)
from app.services.job_modification.modification_lifecycle_service import (
    InvalidProposalTransitionError,
)
from app.services.job_modification.modification_validation_service import (
    ModificationAuthorizationError,
)
from app.services.job_modification.proposal_service import (
    ModificationProposalError,
    accept_modification_proposal,
    create_modification_proposal,
    reject_or_cancel_proposal,
)
from app.services.job_modification.remote_eligibility_service import (
    evaluate_remote_eligibility,
)
from app.services.job_modification.version_comparison_service import (
    compare_and_persist_versions,
)

router = APIRouter(tags=["job-modifications"])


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


async def _get_scoped_proposal(
    db: AsyncSession, proposal_id: uuid.UUID, user: User
) -> JobModificationProposal:
    proposal = (
        await db.execute(
            select(JobModificationProposal).where(
                JobModificationProposal.id == proposal_id
            )
        )
    ).scalar_one_or_none()
    if proposal is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Modification proposal not found",
        )
    enforce_company_scope(user, proposal.company_id)
    return proposal


@router.post(
    "/jobs/{job_id}/modifications",
    response_model=JobModificationCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_modification_endpoint(
    job_id: uuid.UUID,
    payload: CreateModificationRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("jobs.modifications.create"))
    ],
) -> JobModificationCreateResponse:
    verify_csrf_if_cookie_auth(request)
    job = await _get_scoped_job(db, job_id, current_user)
    ip, ua = _client_info(request)
    try:
        proposal, replay = await create_modification_proposal(
            db,
            job=job,
            actor_user_id=current_user.id,
            proposal_type=payload.proposal_type,
            instructions=payload.instructions,
            target_work_arrangement=payload.target_work_arrangement,
            source_version_number=payload.source_version_number,
            company_policy_permits_target=payload.company_policy_permits_target,
            eligible_regions=payload.eligible_regions,
            user_confirmed_inputs=payload.user_confirmed_inputs,
            idempotency_key=payload.idempotency_key,
            provider_override=payload.provider,
            ip_address=ip,
            user_agent=ua,
        )
    except ModificationAuthorizationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except ModificationProposalError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    return JobModificationCreateResponse(
        proposal=JobModificationProposalOut.model_validate(proposal),
        idempotent_replay=replay,
    )


@router.post(
    "/jobs/{job_id}/optimize",
    response_model=JobModificationCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def optimize_job_endpoint(
    job_id: uuid.UUID,
    payload: OptimizeJobRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("jobs.modifications.create"))
    ],
) -> JobModificationCreateResponse:
    verify_csrf_if_cookie_auth(request)
    job = await _get_scoped_job(db, job_id, current_user)
    ip, ua = _client_info(request)
    try:
        proposal, replay = await create_modification_proposal(
            db,
            job=job,
            actor_user_id=current_user.id,
            proposal_type="DESCRIPTION_OPTIMIZATION",
            instructions=payload.instructions or "Optimize readability and structure.",
            source_version_number=payload.source_version_number,
            user_confirmed_inputs=payload.user_confirmed_inputs,
            idempotency_key=payload.idempotency_key,
            provider_override=payload.provider,
            ip_address=ip,
            user_agent=ua,
        )
    except ModificationAuthorizationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except ModificationProposalError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    return JobModificationCreateResponse(
        proposal=JobModificationProposalOut.model_validate(proposal),
        idempotent_replay=replay,
    )


@router.get(
    "/jobs/{job_id}/modifications",
    response_model=list[JobModificationProposalOut],
)
async def list_job_modifications_endpoint(
    job_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("jobs.modifications.read"))
    ],
) -> list[JobModificationProposalOut]:
    await _get_scoped_job(db, job_id, current_user)
    items = (
        await db.execute(
            select(JobModificationProposal)
            .where(JobModificationProposal.job_id == job_id)
            .order_by(JobModificationProposal.created_at.desc())
        )
    ).scalars().all()
    return [JobModificationProposalOut.model_validate(i) for i in items]


@router.get(
    "/modifications/{proposal_id}",
    response_model=JobModificationProposalOut,
)
async def get_modification_endpoint(
    proposal_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("jobs.modifications.read"))
    ],
) -> JobModificationProposalOut:
    proposal = await _get_scoped_proposal(db, proposal_id, current_user)
    return JobModificationProposalOut.model_validate(proposal)


@router.post(
    "/modifications/{proposal_id}/regenerate",
    response_model=JobModificationCreateResponse,
)
async def regenerate_modification_endpoint(
    proposal_id: uuid.UUID,
    payload: RegenerateModificationRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("jobs.modifications.regenerate"))
    ],
) -> JobModificationCreateResponse:
    verify_csrf_if_cookie_auth(request)
    proposal = await _get_scoped_proposal(db, proposal_id, current_user)
    job = await _get_scoped_job(db, proposal.job_id, current_user)
    ip, ua = _client_info(request)
    try:
        new_prop, replay = await create_modification_proposal(
            db,
            job=job,
            actor_user_id=current_user.id,
            proposal_type=proposal.proposal_type,
            instructions=payload.instructions
            or (proposal.requested_changes or {}).get("instructions"),
            target_work_arrangement=payload.target_work_arrangement
            or proposal.proposed_work_arrangement,
            company_policy_permits_target=payload.company_policy_permits_target,
            eligible_regions=payload.eligible_regions,
            provider_override=payload.provider,
            ip_address=ip,
            user_agent=ua,
        )
    except ModificationAuthorizationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except ModificationProposalError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    return JobModificationCreateResponse(
        proposal=JobModificationProposalOut.model_validate(new_prop),
        idempotent_replay=replay,
    )


@router.post(
    "/modifications/{proposal_id}/accept",
    response_model=JobModificationAcceptResponse,
)
async def accept_modification_endpoint(
    proposal_id: uuid.UUID,
    payload: ProposalDecisionRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("jobs.modifications.accept"))
    ],
) -> JobModificationAcceptResponse:
    verify_csrf_if_cookie_auth(request)
    proposal = await _get_scoped_proposal(db, proposal_id, current_user)
    job = await _get_scoped_job(db, proposal.job_id, current_user)
    ip, ua = _client_info(request)
    try:
        updated_prop, new_ver = await accept_modification_proposal(
            db,
            proposal=proposal,
            job=job,
            actor_user_id=current_user.id,
            comment=payload.comment,
            ip_address=ip,
            user_agent=ua,
        )
    except ModificationAuthorizationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except InvalidProposalTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return JobModificationAcceptResponse(
        proposal=JobModificationProposalOut.model_validate(updated_prop),
        new_version_id=new_ver.id,
        new_version_number=new_ver.version_number,
        job_status=job.status,
    )


@router.post(
    "/modifications/{proposal_id}/reject",
    response_model=JobModificationProposalOut,
)
async def reject_modification_endpoint(
    proposal_id: uuid.UUID,
    payload: ProposalDecisionRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("jobs.modifications.reject"))
    ],
) -> JobModificationProposalOut:
    verify_csrf_if_cookie_auth(request)
    proposal = await _get_scoped_proposal(db, proposal_id, current_user)
    ip, ua = _client_info(request)
    try:
        updated = await reject_or_cancel_proposal(
            db,
            proposal=proposal,
            target_status="REJECTED",
            actor_user_id=current_user.id,
            comment=payload.comment,
            ip_address=ip,
            user_agent=ua,
        )
    except ModificationProposalError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except InvalidProposalTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return JobModificationProposalOut.model_validate(updated)


@router.post(
    "/modifications/{proposal_id}/cancel",
    response_model=JobModificationProposalOut,
)
async def cancel_modification_endpoint(
    proposal_id: uuid.UUID,
    payload: ProposalDecisionRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("jobs.modifications.cancel"))
    ],
) -> JobModificationProposalOut:
    verify_csrf_if_cookie_auth(request)
    proposal = await _get_scoped_proposal(db, proposal_id, current_user)
    ip, ua = _client_info(request)
    try:
        updated = await reject_or_cancel_proposal(
            db,
            proposal=proposal,
            target_status="CANCELLED",
            actor_user_id=current_user.id,
            comment=payload.comment,
            ip_address=ip,
            user_agent=ua,
        )
    except InvalidProposalTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return JobModificationProposalOut.model_validate(updated)


@router.get(
    "/modifications/{proposal_id}/history",
    response_model=list[JobModificationActionOut],
)
async def get_modification_history_endpoint(
    proposal_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("jobs.modifications.read"))
    ],
) -> list[JobModificationActionOut]:
    await _get_scoped_proposal(db, proposal_id, current_user)
    actions = (
        await db.execute(
            select(JobModificationAction)
            .where(JobModificationAction.proposal_id == proposal_id)
            .order_by(JobModificationAction.created_at.asc())
        )
    ).scalars().all()
    return [JobModificationActionOut.model_validate(a) for a in actions]


@router.post(
    "/jobs/{job_id}/remote-eligibility",
    response_model=RemoteEligibilityEvaluationOut,
)
async def evaluate_remote_eligibility_endpoint(
    job_id: uuid.UUID,
    payload: EvaluateRemoteEligibilityRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("jobs.remote_eligibility.evaluate"))
    ],
) -> RemoteEligibilityEvaluationOut:
    verify_csrf_if_cookie_auth(request)
    job = await _get_scoped_job(db, job_id, current_user)
    ver_num = payload.source_version_number or job.current_version_number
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
    ip, ua = _client_info(request)
    evaluation = await evaluate_remote_eligibility(
        db,
        job=job,
        version=version,
        target_work_arrangement=payload.target_work_arrangement,
        actor_user_id=current_user.id,
        company_policy_permits=payload.company_policy_permits,
        eligible_regions=payload.eligible_regions,
        physical_attendance_required=payload.physical_attendance_required,
        ip_address=ip,
        user_agent=ua,
    )
    return RemoteEligibilityEvaluationOut.model_validate(evaluation)


@router.get(
    "/jobs/{job_id}/remote-eligibility",
    response_model=list[RemoteEligibilityEvaluationOut],
)
async def list_remote_eligibility_endpoint(
    job_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[
        User, Depends(require_permissions("jobs.remote_eligibility.read"))
    ],
) -> list[RemoteEligibilityEvaluationOut]:
    await _get_scoped_job(db, job_id, current_user)
    items = (
        await db.execute(
            select(RemoteEligibilityEvaluation)
            .where(RemoteEligibilityEvaluation.job_id == job_id)
            .order_by(RemoteEligibilityEvaluation.created_at.desc())
        )
    ).scalars().all()
    return [RemoteEligibilityEvaluationOut.model_validate(i) for i in items]


@router.get("/jobs/{job_id}/compare", response_model=JobVersionComparisonOut)
async def compare_job_versions_endpoint(
    job_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[User, Depends(require_permissions("jobs.versions.compare"))],
    source_version_id: Annotated[uuid.UUID, Query()],
    target_version_id: Annotated[uuid.UUID, Query()],
) -> JobVersionComparisonOut:
    await _get_scoped_job(db, job_id, current_user)
    source_ver = (
        await db.execute(
            select(JobGenerationVersion).where(
                JobGenerationVersion.id == source_version_id,
                JobGenerationVersion.job_id == job_id,
            )
        )
    ).scalar_one_or_none()
    target_ver = (
        await db.execute(
            select(JobGenerationVersion).where(
                JobGenerationVersion.id == target_version_id,
                JobGenerationVersion.job_id == job_id,
            )
        )
    ).scalar_one_or_none()
    if source_ver is None or target_ver is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Source or target version not found for this job",
        )
    comparison = await compare_and_persist_versions(
        db,
        source_version=source_ver,
        target_version=target_ver,
        actor_user_id=current_user.id,
    )
    return JobVersionComparisonOut.model_validate(comparison)
