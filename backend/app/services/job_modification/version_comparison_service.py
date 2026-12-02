"""Deterministic side-by-side version comparison and material-change detection."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job_generation import JobGenerationVersion
from app.models.job_modification import JobVersionComparison


def _list_diff(old_list: list[str], new_list: list[str]) -> tuple[list[str], list[str]]:
    old_set = list(dict.fromkeys(old_list))
    new_set = list(dict.fromkeys(new_list))
    added = [item for item in new_set if item not in old_set]
    removed = [item for item in old_set if item not in new_set]
    return added, removed


def compute_structured_comparison(
    source_output: dict[str, Any],
    target_output: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Compute deterministic field diffs and classify material vs stylistic changes."""
    resp_added, resp_removed = _list_diff(
        source_output.get("responsibilities") or [],
        target_output.get("responsibilities") or [],
    )
    req_added, req_removed = _list_diff(
        source_output.get("required_qualifications") or [],
        target_output.get("required_qualifications") or [],
    )
    skills_added, skills_removed = _list_diff(
        source_output.get("skills") or [],
        target_output.get("skills") or [],
    )

    material_categories: list[str] = []

    if (
        source_output.get("salary_min") != target_output.get("salary_min")
        or source_output.get("salary_max") != target_output.get("salary_max")
        or source_output.get("salary_currency") != target_output.get("salary_currency")
        or (source_output.get("benefits") or []) != (target_output.get("benefits") or [])
    ):
        material_categories.append("COMPENSATION")

    if source_output.get("employment_type") != target_output.get("employment_type"):
        material_categories.append("EMPLOYMENT_CONDITION")

    if source_output.get("location") != target_output.get("location"):
        material_categories.append("LOCATION")

    if source_output.get("workplace_type") != target_output.get("workplace_type"):
        material_categories.append("WORK_ARRANGEMENT")

    if req_added or req_removed:
        material_categories.append("QUALIFICATION")

    if resp_added or resp_removed or source_output.get("title") != target_output.get("title"):
        material_categories.append("CONTENT")

    if not material_categories and source_output.get("summary") != target_output.get("summary"):
        material_categories.append("STYLISTIC")

    is_material = any(c != "STYLISTIC" for c in material_categories)

    comparison_data = {
        "original_title": source_output.get("title"),
        "modified_title": target_output.get("title"),
        "original_work_arrangement": source_output.get("workplace_type"),
        "modified_work_arrangement": target_output.get("workplace_type"),
        "original_description": source_output.get("summary"),
        "modified_description": target_output.get("summary"),
        "responsibilities_added": resp_added,
        "responsibilities_removed": resp_removed,
        "requirements_added": req_added,
        "requirements_removed": req_removed,
        "skills_added": skills_added,
        "skills_removed": skills_removed,
        "employment_conditions_changed": any(
            c in {"COMPENSATION", "EMPLOYMENT_CONDITION", "LOCATION", "WORK_ARRANGEMENT"}
            for c in material_categories
        ),
    }
    material_summary = {
        "is_material": is_material,
        "categories": material_categories or ["STYLISTIC"],
    }
    return comparison_data, material_summary


async def compare_and_persist_versions(
    db: AsyncSession,
    *,
    source_version: JobGenerationVersion,
    target_version: JobGenerationVersion,
    actor_user_id: uuid.UUID,
) -> JobVersionComparison:
    """Compare two immutable JobGenerationVersion records and persist JobVersionComparison."""
    comparison_data, material_summary = compute_structured_comparison(
        source_version.structured_output or {},
        target_version.structured_output or {},
    )
    record = JobVersionComparison(
        job_id=source_version.job_id,
        source_version_id=source_version.id,
        target_version_id=target_version.id,
        comparison_data=comparison_data,
        material_change_summary=material_summary,
        created_by=actor_user_id,
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return record
