"""Validation and company-authorization checks for AI job modifications."""

from __future__ import annotations

import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.ai.schemas import AIGeneratedJobOutput
from app.models.company import Company
from app.models.onboarding import CompanyAuthorization
from app.services.job_generation.job_validator import validate_generated_job

_PHYSICAL_RE = re.compile(
    r"\b(warehouse|forklift|on-site\s+hardware|physical\s+inspection|"
    r"in-person\s+retail|laboratory\s+equipment|machinery|mandatory\s+onsite)\b",
    re.IGNORECASE,
)


class ModificationAuthorizationError(ValueError):
    """Raised when company verification or authorization is missing or revoked."""

    def __init__(self, message: str, *, status_code: int = 403) -> None:
        super().__init__(message)
        self.status_code = status_code


async def ensure_modification_authorized(
    db: AsyncSession, company_id: uuid.UUID
) -> Company:
    """Verify company exists, is not suspended/opted-out, and has active non-revoked authorization."""
    company = (
        await db.execute(select(Company).where(Company.id == company_id))
    ).scalar_one_or_none()
    if company is None:
        raise ModificationAuthorizationError("Company not found.", status_code=404)

    if company.lifecycle_status in {"SUSPENDED", "OPTED_OUT"}:
        raise ModificationAuthorizationError(
            f"Company lifecycle '{company.lifecycle_status}' blocks job modification.",
            status_code=403,
        )

    auths = (
        await db.execute(
            select(CompanyAuthorization).where(
                CompanyAuthorization.company_id == company_id,
                CompanyAuthorization.authorization_status == "APPROVED",
                CompanyAuthorization.revoked_at.is_(None),
            )
        )
    ).scalars().all()
    if not auths:
        raise ModificationAuthorizationError(
            "Company has no active, non-revoked authorization for job modification.",
            status_code=403,
        )
    return company


def validate_modification_proposal(
    *,
    source_output: dict[str, Any],
    proposed_output: AIGeneratedJobOutput,
    provenance_data: dict[str, Any],
) -> dict[str, Any]:
    """Run deterministic Phase 7 validation plus Phase 9 integrity & physical-requirement checks."""
    base_val = validate_generated_job(proposed_output, generation_input=None)
    result = base_val.model_dump()

    # Check if physical requirements were silently removed
    src_text = " ".join(
        [
            str(source_output.get("summary") or ""),
            *(source_output.get("responsibilities") or []),
            *(source_output.get("required_qualifications") or []),
        ]
    )
    prop_text = " ".join(
        [
            proposed_output.summary,
            *proposed_output.responsibilities,
            *proposed_output.required_qualifications,
        ]
    )
    src_physical = {m.group(0).lower() for m in _PHYSICAL_RE.finditer(src_text)}
    prop_physical = {m.group(0).lower() for m in _PHYSICAL_RE.finditer(prop_text)}
    if src_physical and not src_physical.issubset(prop_physical):
        result["is_valid"] = False
        result["errors"].append(
            {
                "code": "PHYSICAL_REQUIREMENT_REMOVED",
                "field": "responsibilities",
                "severity": "error",
                "message": "Physical attendance or onsite equipment requirements cannot be silently removed.",
            }
        )

    unsupported = provenance_data.get("unsupported_claims") or []
    if unsupported:
        result["is_valid"] = False
        for claim in unsupported:
            result["errors"].append(
                {
                    "code": f"UNSUPPORTED_CLAIM:{claim}",
                    "field": "structured_output",
                    "severity": "error",
                    "message": f"Unsupported employment claim detected: {claim}",
                }
            )

    return result
