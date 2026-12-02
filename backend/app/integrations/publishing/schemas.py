"""Provider-independent schemas for controlled job publishing."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class PublishingPayload(BaseModel):
    """Normalized internal-to-provider publishing contract."""

    job_id: str
    job_version_id: str
    company_id: str
    indeed_employer_id: str
    sourced_posting_id: str
    title: str
    description: str
    location: str
    employment_type: str
    work_arrangement: str = "ONSITE"
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    language: str = "en"
    job_url: str | None = None
    mapping_version: str = "2026-12.v1"
    idempotency_key: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class NormalizedPublishingResult(BaseModel):
    """Normalized result returned by any PublishingProvider."""

    status: str  # PUBLISHED | UPDATED | EXPIRED | FAILED | UNKNOWN
    provider: str
    environment: str  # mock | sandbox | production
    is_mock: bool = False
    provider_reference: str | None = None
    sourced_posting_id: str | None = None
    error_code: str | None = None
    error_message_safe: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)
