"""Tenant-isolated duplicate job detection."""

from __future__ import annotations

import re
import uuid
from difflib import SequenceMatcher
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job_generation import Job

_ABBREVIATIONS = {
    "sr": "senior",
    "sr.": "senior",
    "jr": "junior",
    "jr.": "junior",
    "eng": "engineer",
    "mgr": "manager",
    "dev": "developer",
}


def normalize_job_title(title: str) -> str:
    """Normalize a job title for deterministic duplicate comparison."""
    tokens = re.findall(r"[a-z0-9]+", title.lower())
    normalized = [_ABBREVIATIONS.get(tok, tok) for tok in tokens]
    return " ".join(normalized)


async def find_potential_duplicates(
    db: AsyncSession,
    *,
    company_id: uuid.UUID,
    title: str,
    location: str | None = None,
    exclude_job_id: uuid.UUID | None = None,
    threshold: float = 0.72,
) -> list[dict[str, Any]]:
    """Find non-archived jobs within the same company that closely match title/location."""
    stmt = select(Job).where(
        Job.company_id == company_id,
        Job.status != "ARCHIVED",
    )
    if exclude_job_id is not None:
        stmt = stmt.where(Job.id != exclude_job_id)

    existing_jobs = (await db.execute(stmt)).scalars().all()
    target_norm = normalize_job_title(title)
    target_tokens = set(target_norm.split())
    target_loc = (location or "").strip().lower()

    matches: list[dict[str, Any]] = []
    for job in existing_jobs:
        candidate_norm = job.normalized_title or normalize_job_title(job.title)
        candidate_tokens = set(candidate_norm.split())

        seq_ratio = SequenceMatcher(None, target_norm, candidate_norm).ratio()
        union = target_tokens | candidate_tokens
        jaccard = (len(target_tokens & candidate_tokens) / len(union)) if union else 0.0
        title_score = (0.6 * seq_ratio) + (0.4 * jaccard)

        loc_bonus = 0.0
        if target_loc and job.location and target_loc == job.location.strip().lower():
            loc_bonus = 0.08

        similarity = min(1.0, round(title_score + loc_bonus, 3))
        if similarity >= threshold:
            matches.append(
                {
                    "job_id": str(job.id),
                    "title": job.title,
                    "location": job.location,
                    "status": job.status,
                    "similarity": similarity,
                }
            )

    matches.sort(key=lambda item: item["similarity"], reverse=True)
    return matches
