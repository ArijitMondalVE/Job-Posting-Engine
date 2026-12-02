"""Versioned mapper between internal job versions and Indeed Job Sync payloads."""

from __future__ import annotations

from app.integrations.publishing.schemas import PublishingPayload
from app.models.indeed import IndeedEmployerMapping
from app.models.job_generation import Job, JobGenerationVersion

MAPPING_VERSION = "2026-12.v1"


def build_sourced_posting_id(job: Job) -> str:
    """Deterministic stable external posting ID tied to internal job ID."""
    return f"ajpe-job-{job.id}"


def format_job_description(structured: dict) -> str:
    """Render clean plain-text/HTML-safe job description from structured output."""
    parts: list[str] = []
    if structured.get("summary"):
        parts.append(str(structured["summary"]).strip())

    responsibilities = structured.get("responsibilities") or []
    if responsibilities:
        parts.append("Responsibilities:\n" + "\n".join(f"- {r}" for r in responsibilities))

    req_quals = structured.get("required_qualifications") or []
    if req_quals:
        parts.append("Required Qualifications:\n" + "\n".join(f"- {q}" for q in req_quals))

    pref_quals = structured.get("preferred_qualifications") or []
    if pref_quals:
        parts.append("Preferred Qualifications:\n" + "\n".join(f"- {q}" for q in pref_quals))

    skills = structured.get("skills") or []
    if skills:
        parts.append("Skills: " + ", ".join(str(s) for s in skills))

    if structured.get("disclaimer"):
        parts.append(str(structured["disclaimer"]).strip())

    return "\n\n".join(parts)


def map_job_version_to_publishing_payload(
    *,
    job: Job,
    version: JobGenerationVersion,
    employer_mapping: IndeedEmployerMapping | None,
    idempotency_key: str,
    existing_sourced_posting_id: str | None = None,
) -> PublishingPayload:
    """Map an exact immutable JobGenerationVersion into a PublishingPayload."""
    structured = version.structured_output or job.structured_data or {}
    sourced_id = existing_sourced_posting_id or build_sourced_posting_id(job)
    employer_id = (
        employer_mapping.indeed_employer_id
        if employer_mapping is not None
        else f"unmapped-{job.company_id}"
    )

    return PublishingPayload(
        job_id=str(job.id),
        job_version_id=str(version.id),
        company_id=str(job.company_id),
        indeed_employer_id=employer_id,
        sourced_posting_id=sourced_id,
        title=str(structured.get("title") or job.title),
        description=format_job_description(structured),
        location=str(structured.get("location") or job.location),
        employment_type=str(structured.get("employment_type") or job.employment_type),
        work_arrangement=str(structured.get("workplace_type") or job.work_arrangement),
        salary_min=structured.get("salary_min"),
        salary_max=structured.get("salary_max"),
        salary_currency=structured.get("salary_currency"),
        language=str(structured.get("language") or "en"),
        mapping_version=MAPPING_VERSION,
        idempotency_key=idempotency_key,
        metadata={
            "version_number": version.version_number,
            "quality_score": version.quality_score,
        },
    )
