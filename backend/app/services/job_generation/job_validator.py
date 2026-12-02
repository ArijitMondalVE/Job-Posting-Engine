"""Deterministic validation and anti-hallucination provenance checks for jobs."""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field

from app.integrations.ai.schemas import AIGeneratedJobOutput, AIJobGenerationInput

_PLACEHOLDER_RE = re.compile(
    r"\b(tbd|todo|lorem\s+ipsum|insert\s+here)\b|\[insert[^\]]*\]",
    re.IGNORECASE,
)
_BIASED_RE = re.compile(
    r"\b(young\s+and\s+energetic|digital\s+native|recent\s+grad\s+only|"
    r"male\s+only|female\s+only|native\s+english\s+speaker\s+only|"
    r"under\s+30|no\s+older\s+than)\b",
    re.IGNORECASE,
)
_UNVERIFIED_SUPERLATIVE_RE = re.compile(
    r"\b(fortune\s+500|#1\s+workplace|award-winning|billion-dollar|world['’]s\s+best)\b",
    re.IGNORECASE,
)


class ValidationIssue(BaseModel):
    """Single deterministic validation error or warning."""

    code: str
    field: str
    severity: str  # "error" | "warning"
    message: str


class JobValidationResult(BaseModel):
    """Structured deterministic validation outcome."""

    is_valid: bool
    status_recommendation: str  # "VALIDATED" | "NEEDS_REVIEW" | "REJECTED"
    errors: list[ValidationIssue] = Field(default_factory=list)
    warnings: list[ValidationIssue] = Field(default_factory=list)
    provenance_checks: dict[str, Any] = Field(default_factory=dict)


def validate_generated_job(
    output: AIGeneratedJobOutput,
    generation_input: AIJobGenerationInput | None = None,
) -> JobValidationResult:
    """Run deterministic structural, compliance, and provenance validation."""
    errors: list[ValidationIssue] = []
    warnings: list[ValidationIssue] = []

    if len(output.title.strip()) < 3:
        errors.append(
            ValidationIssue(
                code="MISSING_TITLE",
                field="title",
                severity="error",
                message="Job title must be at least 3 characters.",
            )
        )

    if len(output.summary.strip()) < 50:
        errors.append(
            ValidationIssue(
                code="SHORT_SUMMARY",
                field="summary",
                severity="error",
                message="Job summary must be at least 50 characters.",
            )
        )

    if len(output.responsibilities) < 3:
        errors.append(
            ValidationIssue(
                code="INSUFFICIENT_RESPONSIBILITIES",
                field="responsibilities",
                severity="error",
                message="At least 3 responsibilities are required.",
            )
        )

    if len(output.required_qualifications) < 2:
        errors.append(
            ValidationIssue(
                code="INSUFFICIENT_QUALIFICATIONS",
                field="required_qualifications",
                severity="error",
                message="At least 2 required qualifications are required.",
            )
        )

    if not output.location or not output.location.strip():
        errors.append(
            ValidationIssue(
                code="MISSING_LOCATION",
                field="location",
                severity="error",
                message="Location is required.",
            )
        )

    if (
        output.salary_min is not None
        and output.salary_max is not None
        and output.salary_min > output.salary_max
    ):
        errors.append(
            ValidationIssue(
                code="INVALID_SALARY_RANGE",
                field="salary_min",
                severity="error",
                message="salary_min cannot exceed salary_max.",
            )
        )

    provenance_checks: dict[str, Any] = {
        "salary_provenance_ok": True,
        "benefits_provenance_ok": True,
        "remote_provenance_ok": True,
    }

    if generation_input is not None:
        input_has_salary = (
            generation_input.salary_min is not None
            or generation_input.salary_max is not None
        )
        output_has_salary = output.salary_min is not None or output.salary_max is not None
        if output_has_salary and not input_has_salary:
            provenance_checks["salary_provenance_ok"] = False
            errors.append(
                ValidationIssue(
                    code="UNVERIFIED_SALARY",
                    field="salary_min",
                    severity="error",
                    message="Salary figures were generated without verified input salary.",
                )
            )

        if output.benefits and not generation_input.benefits:
            provenance_checks["benefits_provenance_ok"] = False
            errors.append(
                ValidationIssue(
                    code="UNVERIFIED_BENEFITS",
                    field="benefits",
                    severity="error",
                    message="Benefits were generated without verified input benefits.",
                )
            )

        if (
            output.workplace_type.upper() == "REMOTE"
            and generation_input.workplace_type.upper() != "REMOTE"
        ):
            provenance_checks["remote_provenance_ok"] = False
            errors.append(
                ValidationIssue(
                    code="UNVERIFIED_REMOTE_ELIGIBILITY",
                    field="workplace_type",
                    severity="error",
                    message="Remote workplace_type was emitted without explicit remote eligibility.",
                )
            )

    full_text = " ".join(
        [
            output.title,
            output.summary,
            *output.responsibilities,
            *output.required_qualifications,
            *output.preferred_qualifications,
            *output.benefits,
            output.application_instructions or "",
            output.disclaimer or "",
        ]
    )

    if _PLACEHOLDER_RE.search(full_text):
        errors.append(
            ValidationIssue(
                code="PLACEHOLDER_CONTENT",
                field="summary",
                severity="error",
                message="Placeholder text (e.g. TBD, TODO, Lorem ipsum) is not permitted.",
            )
        )

    if _BIASED_RE.search(full_text):
        errors.append(
            ValidationIssue(
                code="BIASED_LANGUAGE",
                field="summary",
                severity="error",
                message="Potentially discriminatory or non-inclusive phrasing detected.",
            )
        )

    if _UNVERIFIED_SUPERLATIVE_RE.search(full_text):
        warnings.append(
            ValidationIssue(
                code="UNVERIFIED_CLAIM",
                field="summary",
                severity="warning",
                message="Unverified superlative or award claim detected; verify before approval.",
            )
        )

    if not output.disclaimer:
        warnings.append(
            ValidationIssue(
                code="MISSING_EEO_DISCLAIMER",
                field="disclaimer",
                severity="warning",
                message="Equal opportunity employer disclaimer is recommended.",
            )
        )

    if errors:
        status_rec = "NEEDS_REVIEW"
        if any(e.code in {"BIASED_LANGUAGE", "PLACEHOLDER_CONTENT"} for e in errors):
            status_rec = "REJECTED"
    else:
        status_rec = "VALIDATED"

    return JobValidationResult(
        is_valid=len(errors) == 0,
        status_recommendation=status_rec,
        errors=errors,
        warnings=warnings,
        provenance_checks=provenance_checks,
    )
