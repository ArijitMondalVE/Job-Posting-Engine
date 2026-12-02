"""Deterministic evidence-based remote and hybrid conversion eligibility engine."""

from __future__ import annotations

import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company import Company
from app.models.job_generation import Job, JobGenerationVersion
from app.models.job_modification import RemoteEligibilityEvaluation
from app.services.audit_service import record_audit_event

EVALUATOR_VERSION = "2026-12.v1"

_PHYSICAL_ATTENDANCE_RE = re.compile(
    r"\b(warehouse|forklift|on-site\s+hardware|physical\s+inspection|"
    r"in-person\s+retail|laboratory\s+equipment|machinery|front\s+desk|"
    r"factory\s+floor|mandatory\s+onsite)\b",
    re.IGNORECASE,
)


async def evaluate_remote_eligibility(
    db: AsyncSession,
    *,
    job: Job,
    version: JobGenerationVersion,
    target_work_arrangement: str,
    actor_user_id: uuid.UUID,
    company_policy_permits: bool | None = None,
    eligible_regions: list[str] | None = None,
    physical_attendance_required: bool | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> RemoteEligibilityEvaluation:
    """Evaluate whether a job can be converted to ONSITE/HYBRID/REMOTE based on evidence."""
    target = target_work_arrangement.strip().upper()
    company = (
        await db.execute(select(Company).where(Company.id == job.company_id))
    ).scalar_one_or_none()

    structured = version.structured_output or job.structured_data or {}
    corpus = " ".join(
        [
            str(structured.get("title") or job.title),
            str(structured.get("summary") or ""),
            *(structured.get("responsibilities") or []),
            *(structured.get("required_qualifications") or []),
        ]
    )

    evidence_references: list[str] = []
    missing_information: list[str] = []
    warnings: list[str] = []
    blocking_reasons: list[str] = []

    # A. Company Policy
    if target in {"REMOTE", "HYBRID"}:
        if company_policy_permits is False:
            blocking_reasons.append("company_policy_disallows_target_arrangement")
        elif company_policy_permits is None:
            missing_information.append("company_remote_hybrid_policy_unconfirmed")
        else:
            evidence_references.append("company_policy:explicitly_confirmed")

    # B. Job Responsibilities (physical attendance check)
    detected_physical = bool(_PHYSICAL_ATTENDANCE_RE.search(corpus))
    is_physical = (
        physical_attendance_required
        if physical_attendance_required is not None
        else detected_physical
    )
    if target == "REMOTE" and is_physical:
        blocking_reasons.append("physical_attendance_or_onsite_equipment_required")
    elif target == "HYBRID" and is_physical:
        warnings.append("role_contains_physical_attendance_indicators")

    # C. Geographic Eligibility
    has_country = bool(company and (company.country_code or company.country))
    if target in {"REMOTE", "HYBRID"}:
        if eligible_regions:
            evidence_references.append(
                f"eligible_regions:{','.join(eligible_regions)}"
            )
        elif has_country:
            warnings.append("explicit_remote_regions_not_specified_using_company_country")
            if target == "REMOTE":
                missing_information.append("permitted_remote_hiring_regions")
        else:
            missing_information.append("hiring_country_and_regions_unknown")

    # D. Operational Requirements
    if company is None or company.lifecycle_status in {"SUSPENDED", "OPTED_OUT"}:
        blocking_reasons.append("company_lifecycle_not_eligible")

    criteria_results: dict[str, Any] = {
        "company_policy": {
            "permits_target": company_policy_permits,
            "status": (
                "PASS"
                if company_policy_permits is True or target == "ONSITE"
                else ("FAIL" if company_policy_permits is False else "MISSING")
            ),
        },
        "job_responsibilities": {
            "physical_attendance_detected": detected_physical,
            "physical_attendance_required": is_physical,
        },
        "geographic_eligibility": {
            "company_country": company.country_code if company else None,
            "eligible_regions": eligible_regions or [],
        },
        "operational_requirements": {
            "target_work_arrangement": target,
        },
    }

    if blocking_reasons:
        result = "INELIGIBLE"
    elif missing_information:
        result = "INSUFFICIENT_INFORMATION"
    elif warnings:
        result = "REQUIRES_REVIEW"
    else:
        result = "ELIGIBLE"

    evaluation = RemoteEligibilityEvaluation(
        company_id=job.company_id,
        job_id=job.id,
        source_version_id=version.id,
        target_work_arrangement=target,
        result=result,
        criteria_results=criteria_results,
        evidence_references=evidence_references,
        missing_information=missing_information,
        warnings=warnings,
        blocking_reasons=blocking_reasons,
        evaluator_version=EVALUATOR_VERSION,
        evaluated_by=actor_user_id,
    )
    db.add(evaluation)
    await record_audit_event(
        db,
        action="job.remote_eligibility.evaluated",
        resource_type="remote_eligibility_evaluation",
        actor_user_id=actor_user_id,
        resource_id=str(job.id),
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={
            "company_id": str(job.company_id),
            "source_version_id": str(version.id),
            "target_work_arrangement": target,
            "result": result,
        },
    )
    await db.commit()
    await db.refresh(evaluation)
    return evaluation
