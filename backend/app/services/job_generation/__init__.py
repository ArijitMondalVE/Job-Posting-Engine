"""Job generation service layer exports."""

from app.services.job_generation.company_context_service import get_company_context
from app.services.job_generation.duplicate_detection_service import (
    find_potential_duplicates,
    normalize_job_title,
)
from app.services.job_generation.generation_service import (
    archive_job_record,
    generate_job_draft,
    list_jobs_paginated,
    regenerate_job,
    update_job_manually,
    validate_job_record,
)
from app.services.job_generation.job_quality_service import evaluate_job_quality
from app.services.job_generation.job_validator import validate_generated_job
from app.services.job_generation.prompt_builder import (
    PROMPT_VERSION,
    build_job_generation_prompt,
    sanitize_user_text,
)
from app.services.job_generation.skills_extraction_service import (
    extract_and_normalize_skills,
)
from app.services.job_generation.version_service import (
    create_immutable_version,
    diff_job_versions,
    get_job_version,
    list_job_versions,
)

__all__ = [
    "PROMPT_VERSION",
    "archive_job_record",
    "build_job_generation_prompt",
    "create_immutable_version",
    "diff_job_versions",
    "evaluate_job_quality",
    "extract_and_normalize_skills",
    "find_potential_duplicates",
    "generate_job_draft",
    "get_company_context",
    "get_job_version",
    "list_job_versions",
    "list_jobs_paginated",
    "normalize_job_title",
    "regenerate_job",
    "sanitize_user_text",
    "update_job_manually",
    "validate_generated_job",
    "validate_job_record",
]
