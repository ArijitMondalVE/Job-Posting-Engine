"""Immutable job version history and diffing helpers."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job_generation import JobGenerationVersion


async def create_immutable_version(
    db: AsyncSession,
    *,
    job_id: uuid.UUID,
    structured_output: dict[str, Any],
    provenance_metadata: dict[str, Any],
    provider_metadata: dict[str, Any],
    prompt_version: str,
    validation_result: dict[str, Any],
    quality_score: int,
    created_by: uuid.UUID | None,
) -> JobGenerationVersion:
    """Append an immutable version snapshot for a job."""
    max_version = (
        await db.execute(
            select(func.max(JobGenerationVersion.version_number)).where(
                JobGenerationVersion.job_id == job_id
            )
        )
    ).scalar_one_or_none()
    next_version = (max_version or 0) + 1

    version = JobGenerationVersion(
        job_id=job_id,
        version_number=next_version,
        structured_output=structured_output,
        provenance_metadata=provenance_metadata,
        provider_metadata=provider_metadata,
        prompt_version=prompt_version,
        validation_result=validation_result,
        quality_score=quality_score,
        created_by=created_by,
    )
    db.add(version)
    await db.flush()
    return version


async def list_job_versions(
    db: AsyncSession, job_id: uuid.UUID
) -> list[JobGenerationVersion]:
    """Return all immutable versions for a job ordered newest-first."""
    stmt = (
        select(JobGenerationVersion)
        .where(JobGenerationVersion.job_id == job_id)
        .order_by(JobGenerationVersion.version_number.desc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def get_job_version(
    db: AsyncSession, job_id: uuid.UUID, version_number: int
) -> JobGenerationVersion | None:
    """Return a specific immutable job version."""
    stmt = select(JobGenerationVersion).where(
        JobGenerationVersion.job_id == job_id,
        JobGenerationVersion.version_number == version_number,
    )
    return (await db.execute(stmt)).scalar_one_or_none()


def diff_job_versions(
    older: JobGenerationVersion, newer: JobGenerationVersion
) -> dict[str, Any]:
    """Compute field-level differences between two immutable job versions."""
    old_data = older.structured_output or {}
    new_data = newer.structured_output or {}
    all_keys = sorted(set(old_data.keys()) | set(new_data.keys()))

    changes: dict[str, dict[str, Any]] = {}
    for key in all_keys:
        if old_data.get(key) != new_data.get(key):
            changes[key] = {
                "before": old_data.get(key),
                "after": new_data.get(key),
            }

    return {
        "job_id": str(newer.job_id),
        "from_version": older.version_number,
        "to_version": newer.version_number,
        "quality_score_delta": newer.quality_score - older.quality_score,
        "changed_fields": list(changes.keys()),
        "changes": changes,
    }
