"""Human approval workflow service with immutable version binding and separation of duties."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.job_generation import Job, JobGenerationVersion
from app.models.publishing import JobApproval, JobApprovalAction
from app.services.audit_service import record_audit_event
from app.services.publishing.lifecycle_service import transition_job_status


class ApprovalError(ValueError):
    """Domain error for approval workflow violations."""

    def __init__(self, message: str, *, status_code: int = 409) -> None:
        super().__init__(message)
        self.status_code = status_code


async def submit_job_for_approval(
    db: AsyncSession,
    *,
    job: Job,
    actor_user_id: uuid.UUID,
    version_number: int | None = None,
    submission_note: str | None = None,
    assigned_reviewer_id: uuid.UUID | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> JobApproval:
    """Submit an exact immutable JobGenerationVersion for human approval."""
    if job.status == "ARCHIVED":
        raise ApprovalError("Archived jobs cannot be submitted for approval.", status_code=409)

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
        raise ApprovalError("Referenced job version not found.", status_code=404)

    val_res = version.validation_result or {}
    if val_res.get("is_valid") is False:
        raise ApprovalError(
            "Job version failed deterministic validation and cannot be submitted for approval.",
            status_code=422,
        )

    existing_pending = (
        await db.execute(
            select(JobApproval).where(
                JobApproval.job_version_id == version.id,
                JobApproval.approval_status == "PENDING_APPROVAL",
            )
        )
    ).scalar_one_or_none()
    if existing_pending is not None:
        raise ApprovalError(
            "An active pending approval already exists for this job version.",
            status_code=409,
        )

    prev_status = job.status
    job.status = transition_job_status(job.status, "PENDING_APPROVAL")
    job.updated_by = actor_user_id

    approval = JobApproval(
        job_id=job.id,
        job_version_id=version.id,
        company_id=job.company_id,
        submitted_by=actor_user_id,
        assigned_reviewer_id=assigned_reviewer_id,
        approval_status="PENDING_APPROVAL",
        submission_note=submission_note,
        quality_score_snapshot=version.quality_score,
        validation_snapshot=val_res,
    )
    db.add(approval)
    await db.flush()

    db.add(
        JobApprovalAction(
            approval_id=approval.id,
            job_id=job.id,
            job_version_id=version.id,
            actor_id=actor_user_id,
            action="SUBMITTED",
            previous_status=prev_status,
            new_status="PENDING_APPROVAL",
            comment=submission_note,
            action_metadata={"version_number": version.version_number},
        )
    )

    await record_audit_event(
        db,
        action="job.approval.submitted",
        resource_type="job_approval",
        actor_user_id=actor_user_id,
        resource_id=str(approval.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={
            "company_id": str(job.company_id),
            "job_id": str(job.id),
            "job_version_id": str(version.id),
            "version_number": version.version_number,
        },
    )

    await db.commit()
    await db.refresh(approval)
    return approval


async def assign_approval_reviewer(
    db: AsyncSession,
    *,
    approval: JobApproval,
    reviewer_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> JobApproval:
    """Assign a reviewer to an active approval."""
    if approval.approval_status != "PENDING_APPROVAL":
        raise ApprovalError("Only pending approvals can be assigned.", status_code=409)

    approval.assigned_reviewer_id = reviewer_id
    db.add(
        JobApprovalAction(
            approval_id=approval.id,
            job_id=approval.job_id,
            job_version_id=approval.job_version_id,
            actor_id=actor_user_id,
            action="ASSIGNED",
            previous_status=approval.approval_status,
            new_status=approval.approval_status,
            comment=f"Assigned reviewer {reviewer_id}",
            action_metadata={"assigned_reviewer_id": str(reviewer_id)},
        )
    )

    await record_audit_event(
        db,
        action="job.approval.assigned",
        resource_type="job_approval",
        actor_user_id=actor_user_id,
        resource_id=str(approval.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={"assigned_reviewer_id": str(reviewer_id)},
    )
    await db.commit()
    await db.refresh(approval)
    return approval


async def decide_approval(
    db: AsyncSession,
    *,
    approval: JobApproval,
    job: Job,
    decision: str,  # APPROVED | REJECTED | CHANGES_REQUESTED
    actor_user_id: uuid.UUID,
    comment: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> JobApproval:
    """Apply an explicit human review decision with separation-of-duties enforcement."""
    if approval.approval_status != "PENDING_APPROVAL":
        raise ApprovalError(
            f"Approval is already in terminal state '{approval.approval_status}'.",
            status_code=409,
        )

    settings = get_settings()
    if (
        decision == "APPROVED"
        and settings.APPROVAL_REQUIRE_SEPARATION_OF_DUTIES
        and approval.submitted_by == actor_user_id
    ):
        raise ApprovalError(
            "Separation of duties violation: submitter cannot approve their own submission.",
            status_code=403,
        )

    if decision in {"REJECTED", "CHANGES_REQUESTED"} and (not comment or not comment.strip()):
        raise ApprovalError(
            f"A reason/comment is required when decision is {decision}.",
            status_code=422,
        )

    prev_approval_status = approval.approval_status
    approval.approval_status = decision
    approval.reviewed_by = actor_user_id
    approval.reviewer_comment = comment
    approval.reviewed_at = datetime.now(UTC)

    job.status = transition_job_status(job.status, decision)
    job.updated_by = actor_user_id

    db.add(
        JobApprovalAction(
            approval_id=approval.id,
            job_id=approval.job_id,
            job_version_id=approval.job_version_id,
            actor_id=actor_user_id,
            action=decision,
            previous_status=prev_approval_status,
            new_status=decision,
            comment=comment,
            action_metadata={"job_version_id": str(approval.job_version_id)},
        )
    )

    await record_audit_event(
        db,
        action=f"job.approval.{decision.lower()}",
        resource_type="job_approval",
        actor_user_id=actor_user_id,
        resource_id=str(approval.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={
            "company_id": str(approval.company_id),
            "job_id": str(approval.job_id),
            "job_version_id": str(approval.job_version_id),
            "decision": decision,
        },
    )

    await db.commit()
    await db.refresh(approval)
    return approval


async def withdraw_approval(
    db: AsyncSession,
    *,
    approval: JobApproval,
    job: Job,
    actor_user_id: uuid.UUID,
    comment: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> JobApproval:
    """Withdraw a pending approval request and return job to NEEDS_REVIEW."""
    if approval.approval_status != "PENDING_APPROVAL":
        raise ApprovalError("Only pending approvals can be withdrawn.", status_code=409)

    prev_status = approval.approval_status
    approval.approval_status = "WITHDRAWN"
    approval.reviewer_comment = comment

    job.status = transition_job_status(job.status, "NEEDS_REVIEW")
    job.updated_by = actor_user_id

    db.add(
        JobApprovalAction(
            approval_id=approval.id,
            job_id=approval.job_id,
            job_version_id=approval.job_version_id,
            actor_id=actor_user_id,
            action="WITHDRAWN",
            previous_status=prev_status,
            new_status="WITHDRAWN",
            comment=comment,
            action_metadata={},
        )
    )

    await record_audit_event(
        db,
        action="job.approval.withdrawn",
        resource_type="job_approval",
        actor_user_id=actor_user_id,
        resource_id=str(approval.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={"job_id": str(approval.job_id)},
    )

    await db.commit()
    await db.refresh(approval)
    return approval


async def list_approvals_paginated(
    db: AsyncSession,
    *,
    company_id: uuid.UUID | None = None,
    accessible_company_ids: list[uuid.UUID] | None = None,
    approval_status: str | None = None,
    job_id: uuid.UUID | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[JobApproval], int]:
    """List approvals with tenant isolation and filters."""
    stmt = select(JobApproval)
    count_stmt = select(func.count(JobApproval.id))

    if company_id is not None:
        stmt = stmt.where(JobApproval.company_id == company_id)
        count_stmt = count_stmt.where(JobApproval.company_id == company_id)
    elif accessible_company_ids is not None:
        stmt = stmt.where(JobApproval.company_id.in_(accessible_company_ids))
        count_stmt = count_stmt.where(JobApproval.company_id.in_(accessible_company_ids))

    if approval_status:
        stmt = stmt.where(JobApproval.approval_status == approval_status)
        count_stmt = count_stmt.where(JobApproval.approval_status == approval_status)

    if job_id is not None:
        stmt = stmt.where(JobApproval.job_id == job_id)
        count_stmt = count_stmt.where(JobApproval.job_id == job_id)

    total = (await db.execute(count_stmt)).scalar_one()
    items = (
        await db.execute(
            stmt.order_by(JobApproval.submitted_at.desc()).limit(limit).offset(offset)
        )
    ).scalars().all()
    return list(items), int(total)


async def list_approval_history(
    db: AsyncSession, approval_id: uuid.UUID
) -> list[JobApprovalAction]:
    """Return append-only historical actions for an approval."""
    stmt = (
        select(JobApprovalAction)
        .where(JobApprovalAction.approval_id == approval_id)
        .order_by(JobApprovalAction.created_at.asc())
    )
    return list((await db.execute(stmt)).scalars().all())
