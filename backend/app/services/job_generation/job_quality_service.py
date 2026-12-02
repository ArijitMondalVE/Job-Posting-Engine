"""Deterministic 100-point job quality scoring engine."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.integrations.ai.schemas import AICompanyContext, AIGeneratedJobOutput
from app.services.job_generation.job_validator import JobValidationResult

_ACTION_VERBS = {
    "design",
    "build",
    "develop",
    "lead",
    "architect",
    "implement",
    "collaborate",
    "own",
    "deliver",
    "maintain",
    "document",
    "monitor",
    "optimize",
    "automate",
    "review",
    "partner",
    "manage",
    "analyze",
}


class QualityEvaluationResult(BaseModel):
    """Explainable 100-point quality evaluation result."""

    overall_score: int
    criterion_scores: dict[str, int] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    improvement_suggestions: list[str] = Field(default_factory=list)


def evaluate_job_quality(
    output: AIGeneratedJobOutput,
    validation: JobValidationResult,
    company_context: AICompanyContext | None = None,
) -> QualityEvaluationResult:
    """Compute a deterministic 0-100 quality score across 7 weighted criteria."""
    warnings: list[str] = [w.message for w in validation.warnings]
    suggestions: list[str] = []

    # 1. Clarity (20 pts)
    clarity = 0
    summary_len = len(output.summary.strip())
    if 120 <= summary_len <= 1200:
        clarity += 12
    elif summary_len >= 50:
        clarity += 7
        suggestions.append("Expand the role summary to 120-1200 characters for clarity.")
    else:
        suggestions.append("Provide a clear role summary of at least 120 characters.")

    if 3 <= len(output.title.strip()) <= 100:
        clarity += 8
    else:
        clarity += 4

    # 2. Completeness (20 pts)
    completeness = 0
    if output.title.strip():
        completeness += 3
    if summary_len >= 50:
        completeness += 3
    if len(output.responsibilities) >= 4:
        completeness += 4
    elif len(output.responsibilities) >= 3:
        completeness += 2
        suggestions.append("Add at least 4 concrete responsibilities.")
    if len(output.required_qualifications) >= 3:
        completeness += 4
    elif len(output.required_qualifications) >= 2:
        completeness += 2
        suggestions.append("Include at least 3 required qualifications.")
    if output.location and output.location.strip():
        completeness += 3
    if output.employment_type and output.workplace_type:
        completeness += 3

    # 3. Specificity (15 pts)
    specificity = 0
    action_hits = sum(
        1
        for item in output.responsibilities
        if item.strip() and item.strip().split()[0].lower().rstrip(",.:") in _ACTION_VERBS
    )
    if action_hits >= 3:
        specificity += 10
    elif action_hits >= 1:
        specificity += 6
        suggestions.append("Start responsibilities with strong action verbs (e.g., Design, Build, Own).")
    else:
        suggestions.append("Use specific action-oriented phrasing in responsibilities.")

    if len(output.preferred_qualifications) >= 1:
        specificity += 5
    else:
        suggestions.append("Consider adding preferred qualifications to help candidates self-assess.")

    # 4. Company Alignment (15 pts)
    company_alignment = 8
    if company_context is not None:
        summary_lower = output.summary.lower()
        if company_context.company_name.lower() in summary_lower:
            company_alignment += 5
        else:
            suggestions.append("Reference the verified company name in the job summary.")
        if (
            not company_context.industry
            or company_context.industry.lower() in summary_lower
        ):
            company_alignment += 2
    else:
        company_alignment = 12

    # 5. Skills Relevance (10 pts)
    skills_count = len(output.skills)
    if skills_count >= 4:
        skills_relevance = 10
    elif skills_count >= 2:
        skills_relevance = 7
        suggestions.append("Add at least 4 normalized skills for better candidate matching.")
    elif skills_count >= 1:
        skills_relevance = 4
        suggestions.append("Add relevant technical and domain skills.")
    else:
        skills_relevance = 0
        suggestions.append("Specify core skills required for the role.")

    # 6. Compensation Transparency (10 pts)
    if output.salary_min is not None and output.salary_max is not None:
        compensation_transparency = 10
    elif output.salary_min is not None or output.salary_max is not None or output.benefits:
        compensation_transparency = 7
        suggestions.append("Provide both minimum and maximum salary range when available.")
    else:
        compensation_transparency = 5
        suggestions.append("Add verified compensation range or benefits if approved by the client.")

    # 7. Compliance Readiness (10 pts)
    compliance_readiness = 10
    if not validation.is_valid:
        compliance_readiness = max(0, 10 - (len(validation.errors) * 4))
        for err in validation.errors:
            suggestions.append(f"Resolve validation error: {err.message}")
    elif not output.disclaimer:
        compliance_readiness = 8
        suggestions.append("Include an equal opportunity employer disclaimer.")

    criterion_scores = {
        "clarity": min(20, clarity),
        "completeness": min(20, completeness),
        "specificity": min(15, specificity),
        "company_alignment": min(15, company_alignment),
        "skills_relevance": min(10, skills_relevance),
        "compensation_transparency": min(10, compensation_transparency),
        "compliance_readiness": min(10, compliance_readiness),
    }
    overall_score = sum(criterion_scores.values())

    return QualityEvaluationResult(
        overall_score=overall_score,
        criterion_scores=criterion_scores,
        warnings=warnings,
        improvement_suggestions=list(dict.fromkeys(suggestions)),
    )
