"""Authoritative server-side SQL aggregations for Phases 3-10."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company import Company
from app.models.domain import Domain
from app.models.indeed import (
    IndeedCareerSiteReadiness,
    IndeedClientIntegration,
    IndeedCommercialSubscription,
    IndeedEmployerMapping,
)
from app.models.job_generation import (
    Job,
    JobGenerationRequest,
    JobGenerationVersion,
    JobQualityEvaluation,
)
from app.models.job_modification import (
    JobModificationProposal,
    RemoteEligibilityEvaluation,
)
from app.models.onboarding import CompanyAuthorization
from app.models.orchestration import (
    OutboxEvent,
    WorkflowDefinition,
    WorkflowExecution,
)
from app.models.publishing import JobApproval, JobPublishingRequest


def _safe_rate(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    return round(numerator / denominator, 4)


def _apply_company_filter(stmt: Any, col: Any, company_ids: list[uuid.UUID] | None) -> Any:
    if company_ids is not None:
        return stmt.where(col.in_(company_ids))
    return stmt


def _apply_date_filter(
    stmt: Any, col: Any, date_from: datetime | None, date_to: datetime | None
) -> Any:
    if date_from is not None:
        stmt = stmt.where(col >= date_from)
    if date_to is not None:
        stmt = stmt.where(col <= date_to)
    return stmt


async def get_platform_overview(
    db: AsyncSession,
    *,
    company_ids: list[uuid.UUID] | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> dict[str, Any]:
    """Compute platform-wide KPIs from authoritative lifecycle & operational records."""
    comp_stmt = _apply_company_filter(
        select(Company.lifecycle_status, func.count(Company.id)).group_by(
            Company.lifecycle_status
        ),
        Company.id,
        company_ids,
    )
    comp_counts = {r[0]: int(r[1]) for r in (await db.execute(comp_stmt)).all()}
    total_companies = sum(comp_counts.values())
    verified_companies = sum(
        comp_counts.get(s, 0)
        for s in ("VERIFIED", "AUTHORIZED", "ONBOARDED", "ACTIVE_PAID_CLIENT")
    )
    authorized_companies = sum(
        comp_counts.get(s, 0)
        for s in ("AUTHORIZED", "ONBOARDED", "ACTIVE_PAID_CLIENT")
    )

    jobs_stmt = _apply_date_filter(
        _apply_company_filter(
            select(Job.status, func.count(Job.id)).group_by(Job.status),
            Job.company_id,
            company_ids,
        ),
        Job.created_at,
        date_from,
        date_to,
    )
    job_counts = {r[0]: int(r[1]) for r in (await db.execute(jobs_stmt)).all()}
    total_jobs = sum(job_counts.values())

    app_stmt = _apply_date_filter(
        _apply_company_filter(
            select(JobApproval.approval_status, func.count(JobApproval.id)).group_by(
                JobApproval.approval_status
            ),
            JobApproval.company_id,
            company_ids,
        ),
        JobApproval.submitted_at,
        date_from,
        date_to,
    )
    app_counts = {r[0]: int(r[1]) for r in (await db.execute(app_stmt)).all()}
    approved_count = app_counts.get("APPROVED", 0)
    rejected_count = app_counts.get("REJECTED", 0)

    pub_stmt = _apply_date_filter(
        _apply_company_filter(
            select(
                JobPublishingRequest.request_status,
                func.count(JobPublishingRequest.id),
            ).group_by(JobPublishingRequest.request_status),
            JobPublishingRequest.company_id,
            company_ids,
        ),
        JobPublishingRequest.requested_at,
        date_from,
        date_to,
    )
    pub_counts = {r[0]: int(r[1]) for r in (await db.execute(pub_stmt)).all()}
    confirmed_published = pub_counts.get("PUBLISHED", 0)
    failed_publishing = pub_counts.get("PUBLISH_FAILED", 0)
    unknown_publishing = pub_counts.get("PUBLISH_STATUS_UNKNOWN", 0)

    wf_active = (
        await db.execute(
            select(func.count(WorkflowDefinition.id)).where(
                WorkflowDefinition.status == "ACTIVE"
            )
        )
    ).scalar_one()

    exec_stmt = _apply_date_filter(
        _apply_company_filter(
            select(WorkflowExecution.status, func.count(WorkflowExecution.id)).group_by(
                WorkflowExecution.status
            ),
            WorkflowExecution.company_id,
            company_ids,
        ),
        WorkflowExecution.created_at,
        date_from,
        date_to,
    )
    exec_counts = {r[0]: int(r[1]) for r in (await db.execute(exec_stmt)).all()}
    wf_completed = exec_counts.get("COMPLETED", 0)
    wf_resolved = wf_completed + exec_counts.get("FAILED", 0) + exec_counts.get("TIMED_OUT", 0)

    qual_stmt = _apply_company_filter(
        select(
            func.avg(JobQualityEvaluation.overall_score),
            func.count(JobQualityEvaluation.id),
        ).select_from(JobQualityEvaluation).join(
            JobGenerationVersion,
            JobQualityEvaluation.job_version_id == JobGenerationVersion.id,
        ).join(Job, JobGenerationVersion.job_id == Job.id),
        Job.company_id,
        company_ids,
    )
    avg_qual_raw, qual_count = (await db.execute(qual_stmt)).one()

    return {
        "total_registered_companies": total_companies,
        "verified_companies": verified_companies,
        "authorized_companies": authorized_companies,
        "active_paid_clients": comp_counts.get("ACTIVE_PAID_CLIENT", 0),
        "suspended_companies": comp_counts.get("SUSPENDED", 0),
        "opted_out_companies": comp_counts.get("OPTED_OUT", 0),
        "total_jobs_generated": total_jobs,
        "jobs_awaiting_approval": app_counts.get("PENDING_APPROVAL", 0),
        "approved_jobs": approved_count,
        "rejected_jobs": rejected_count,
        "confirmed_published_jobs": confirmed_published,
        "failed_publishing_operations": failed_publishing,
        "jobs_requiring_reconciliation": unknown_publishing,
        "active_automation_workflows": int(wf_active),
        "approval_rate": _safe_rate(approved_count, approved_count + rejected_count),
        "publishing_confirmation_rate": _safe_rate(
            confirmed_published, confirmed_published + failed_publishing
        ),
        "workflow_success_rate": _safe_rate(wf_completed, wf_resolved),
        "average_ai_quality_score": (
            round(float(avg_qual_raw), 2) if avg_qual_raw is not None else None
        ),
        "evaluated_job_versions_count": int(qual_count or 0),
    }


async def get_company_analytics(
    db: AsyncSession,
    *,
    company_id: uuid.UUID,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> dict[str, Any]:
    """Compute company-level overview, activity, and performance metrics."""
    company = (
        await db.execute(select(Company).where(Company.id == company_id))
    ).scalar_one_or_none()
    if company is None:
        raise ValueError("Company not found")

    overview = await get_platform_overview(
        db, company_ids=[company_id], date_from=date_from, date_to=date_to
    )

    auth = (
        await db.execute(
            select(CompanyAuthorization)
            .where(CompanyAuthorization.company_id == company_id)
            .order_by(CompanyAuthorization.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    sub = (
        await db.execute(
            select(IndeedCommercialSubscription).where(
                IndeedCommercialSubscription.company_id == company_id
            )
        )
    ).scalar_one_or_none()
    domain = (
        await db.execute(
            select(Domain).where(Domain.company_id == company_id).limit(1)
        )
    ).scalar_one_or_none()
    career = (
        await db.execute(
            select(IndeedCareerSiteReadiness).where(
                IndeedCareerSiteReadiness.company_id == company_id
            )
        )
    ).scalar_one_or_none()
    indeed_int = (
        await db.execute(
            select(IndeedClientIntegration).where(
                IndeedClientIntegration.company_id == company_id
            )
        )
    ).scalar_one_or_none()

    mod_count = (
        await db.execute(
            select(func.count(JobModificationProposal.id)).where(
                JobModificationProposal.company_id == company_id
            )
        )
    ).scalar_one()

    return {
        "company_id": str(company.id),
        "legal_name": company.legal_name,
        "lifecycle_status": company.lifecycle_status,
        "authorization_status": auth.authorization_status if auth else "NONE",
        "subscription_status": sub.subscription_status if sub else "NONE",
        "domain_status": domain.domain_status if domain else "NOT_CONFIGURED",
        "career_site_status": career.career_site_status if career else "NOT_CONFIGURED",
        "indeed_integration_status": (
            indeed_int.integration_status if indeed_int else "NOT_CONFIGURED"
        ),
        "active_modifications": int(mod_count),
        "metrics": overview,
    }


async def list_company_comparison(
    db: AsyncSession,
    *,
    company_ids: list[uuid.UUID] | None = None,
    limit: int = 25,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """Compare companies within authorized scope."""
    stmt = select(Company).order_by(Company.created_at.desc()).limit(limit).offset(offset)
    if company_ids is not None:
        stmt = stmt.where(Company.id.in_(company_ids))
    companies = (await db.execute(stmt)).scalars().all()
    results = []
    for c in companies:
        ov = await get_platform_overview(db, company_ids=[c.id])
        results.append(
            {
                "company_id": str(c.id),
                "legal_name": c.legal_name,
                "lifecycle_status": c.lifecycle_status,
                "total_jobs_generated": ov["total_jobs_generated"],
                "confirmed_published_jobs": ov["confirmed_published_jobs"],
                "approval_rate": ov["approval_rate"],
                "workflow_success_rate": ov["workflow_success_rate"],
                "average_ai_quality_score": ov["average_ai_quality_score"],
            }
        )
    return results


async def get_job_and_ai_analytics(
    db: AsyncSession,
    *,
    company_ids: list[uuid.UUID] | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> dict[str, Any]:
    """Compute job generation, AI provider, and quality distribution metrics."""
    req_stmt = _apply_date_filter(
        _apply_company_filter(
            select(
                JobGenerationRequest.request_status,
                func.count(JobGenerationRequest.id),
            ).group_by(JobGenerationRequest.request_status),
            JobGenerationRequest.company_id,
            company_ids,
        ),
        JobGenerationRequest.created_at,
        date_from,
        date_to,
    )
    req_counts = {r[0]: int(r[1]) for r in (await db.execute(req_stmt)).all()}

    prov_stmt = _apply_date_filter(
        _apply_company_filter(
            select(
                JobGenerationRequest.provider,
                JobGenerationRequest.model,
                func.count(JobGenerationRequest.id),
            ).group_by(JobGenerationRequest.provider, JobGenerationRequest.model),
            JobGenerationRequest.company_id,
            company_ids,
        ),
        JobGenerationRequest.created_at,
        date_from,
        date_to,
    )
    providers = [
        {"provider": r[0], "model": r[1], "request_count": int(r[2])}
        for r in (await db.execute(prov_stmt)).all()
    ]

    qual_stmt = _apply_company_filter(
        select(JobQualityEvaluation.overall_score)
        .select_from(JobQualityEvaluation)
        .join(
            JobGenerationVersion,
            JobQualityEvaluation.job_version_id == JobGenerationVersion.id,
        )
        .join(Job, JobGenerationVersion.job_id == Job.id),
        Job.company_id,
        company_ids,
    )
    scores = [int(r[0]) for r in (await db.execute(qual_stmt)).all()]
    buckets = {"0_49": 0, "50_69": 0, "70_84": 0, "85_100": 0}
    for s in scores:
        if s < 50:
            buckets["0_49"] += 1
        elif s < 70:
            buckets["50_69"] += 1
        elif s < 85:
            buckets["70_84"] += 1
        else:
            buckets["85_100"] += 1

    return {
        "generation_requests_total": sum(req_counts.values()),
        "generation_completed": req_counts.get("COMPLETED", 0),
        "generation_failed": req_counts.get("FAILED", 0),
        "provider_breakdown": providers,
        "quality_distribution": buckets,
        "evaluated_versions_count": len(scores),
        "average_quality_score": round(sum(scores) / len(scores), 2) if scores else None,
    }


async def get_publishing_analytics(
    db: AsyncSession,
    *,
    company_ids: list[uuid.UUID] | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> dict[str, Any]:
    """Compute publishing & Indeed sync analytics without counting unknown/pending as success."""
    pub_stmt = _apply_date_filter(
        _apply_company_filter(
            select(
                JobPublishingRequest.request_status,
                func.count(JobPublishingRequest.id),
            ).group_by(JobPublishingRequest.request_status),
            JobPublishingRequest.company_id,
            company_ids,
        ),
        JobPublishingRequest.requested_at,
        date_from,
        date_to,
    )
    counts = {r[0]: int(r[1]) for r in (await db.execute(pub_stmt)).all()}
    confirmed = counts.get("PUBLISHED", 0)
    failed = counts.get("PUBLISH_FAILED", 0)
    unknown = counts.get("PUBLISH_STATUS_UNKNOWN", 0)
    expired = counts.get("EXPIRED", 0)
    pending = counts.get("PUBLISH_REQUESTED", 0) + counts.get("PUBLISHING", 0)

    emp_mappings = (
        await db.execute(
            _apply_company_filter(
                select(func.count(IndeedEmployerMapping.id)),
                IndeedEmployerMapping.company_id,
                company_ids,
            )
        )
    ).scalar_one()

    return {
        "total_requests": sum(counts.values()),
        "confirmed_published": confirmed,
        "failed": failed,
        "unknown_reconciliation_backlog": unknown,
        "pending": pending,
        "expired": expired,
        "publishing_confirmation_rate": _safe_rate(confirmed, confirmed + failed),
        "publishing_failure_rate": _safe_rate(failed, confirmed + failed),
        "employer_mappings_count": int(emp_mappings),
        "status_breakdown": counts,
    }


async def get_modification_analytics(
    db: AsyncSession,
    *,
    company_ids: list[uuid.UUID] | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> dict[str, Any]:
    """Compute Phase 9 modification & remote/hybrid eligibility analytics."""
    mod_stmt = _apply_date_filter(
        _apply_company_filter(
            select(
                JobModificationProposal.status,
                func.count(JobModificationProposal.id),
            ).group_by(JobModificationProposal.status),
            JobModificationProposal.company_id,
            company_ids,
        ),
        JobModificationProposal.created_at,
        date_from,
        date_to,
    )
    mod_counts = {r[0]: int(r[1]) for r in (await db.execute(mod_stmt)).all()}

    rem_stmt = _apply_date_filter(
        _apply_company_filter(
            select(
                RemoteEligibilityEvaluation.result,
                func.count(RemoteEligibilityEvaluation.id),
            ).group_by(RemoteEligibilityEvaluation.result),
            RemoteEligibilityEvaluation.company_id,
            company_ids,
        ),
        RemoteEligibilityEvaluation.created_at,
        date_from,
        date_to,
    )
    rem_counts = {r[0]: int(r[1]) for r in (await db.execute(rem_stmt)).all()}

    return {
        "total_proposals": sum(mod_counts.values()),
        "accepted_proposals": mod_counts.get("ACCEPTED_FOR_EDITING", 0),
        "rejected_proposals": mod_counts.get("REJECTED", 0),
        "cancelled_proposals": mod_counts.get("CANCELLED", 0),
        "proposal_status_breakdown": mod_counts,
        "remote_eligibility_total": sum(rem_counts.values()),
        "remote_eligible": rem_counts.get("ELIGIBLE", 0),
        "remote_ineligible": rem_counts.get("INELIGIBLE", 0),
        "remote_requires_review": rem_counts.get("REQUIRES_REVIEW", 0),
        "remote_insufficient_information": rem_counts.get("INSUFFICIENT_INFORMATION", 0),
    }


async def get_automation_analytics(
    db: AsyncSession,
    *,
    company_ids: list[uuid.UUID] | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> dict[str, Any]:
    """Compute Phase 10 workflow execution and outbox analytics."""
    exec_stmt = _apply_date_filter(
        _apply_company_filter(
            select(
                WorkflowExecution.status, func.count(WorkflowExecution.id)
            ).group_by(WorkflowExecution.status),
            WorkflowExecution.company_id,
            company_ids,
        ),
        WorkflowExecution.created_at,
        date_from,
        date_to,
    )
    counts = {r[0]: int(r[1]) for r in (await db.execute(exec_stmt)).all()}
    completed = counts.get("COMPLETED", 0)
    failed = counts.get("FAILED", 0) + counts.get("TIMED_OUT", 0)
    pending_outbox = (
        await db.execute(
            select(func.count(OutboxEvent.id)).where(OutboxEvent.status == "PENDING")
        )
    ).scalar_one()

    return {
        "total_executions": sum(counts.values()),
        "running": counts.get("RUNNING", 0),
        "completed": completed,
        "failed": failed,
        "waiting_for_approval": counts.get("WAITING_FOR_APPROVAL", 0),
        "needs_reconciliation": counts.get("NEEDS_RECONCILIATION", 0),
        "workflow_success_rate": _safe_rate(completed, completed + failed),
        "pending_outbox_events": int(pending_outbox),
        "status_breakdown": counts,
    }
