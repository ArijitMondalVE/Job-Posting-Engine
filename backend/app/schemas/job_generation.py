"""Pydantic schemas for AI Job Generation & Job Lifecycle APIs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class JobGenerateRequest(BaseModel):
    """Payload to generate an AI-drafted job posting."""

    company_id: uuid.UUID
    role_title: str = Field(..., min_length=2, max_length=255)
    department: str | None = Field(default=None, max_length=120)
    employment_type: str = Field(default="FULL_TIME", max_length=40)
    workplace_type: str = Field(default="ONSITE", max_length=40)
    seniority_level: str | None = Field(default=None, max_length=80)
    location: str | None = Field(default=None, max_length=255)
    salary_min: float | None = Field(default=None, ge=0)
    salary_max: float | None = Field(default=None, ge=0)
    salary_currency: str | None = Field(default=None, max_length=10)
    benefits: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    responsibilities_seed: list[str] = Field(default_factory=list)
    qualifications_seed: list[str] = Field(default_factory=list)
    tone: str = Field(default="professional", max_length=40)
    target_length: str = Field(default="standard", max_length=40)
    additional_instructions: str | None = Field(default=None, max_length=1500)
    language: str = Field(default="en", max_length=16)
    idempotency_key: str | None = Field(default=None, max_length=128)
    provider: str | None = Field(default=None, max_length=64)


class JobRegenerateRequest(BaseModel):
    """Payload to regenerate an existing job posting as a new immutable version."""

    role_title: str | None = Field(default=None, min_length=2, max_length=255)
    department: str | None = Field(default=None, max_length=120)
    employment_type: str | None = Field(default=None, max_length=40)
    workplace_type: str | None = Field(default=None, max_length=40)
    seniority_level: str | None = Field(default=None, max_length=80)
    location: str | None = Field(default=None, max_length=255)
    salary_min: float | None = Field(default=None, ge=0)
    salary_max: float | None = Field(default=None, ge=0)
    salary_currency: str | None = Field(default=None, max_length=10)
    benefits: list[str] | None = None
    skills: list[str] | None = None
    responsibilities_seed: list[str] | None = None
    qualifications_seed: list[str] | None = None
    tone: str = Field(default="professional", max_length=40)
    target_length: str = Field(default="standard", max_length=40)
    additional_instructions: str | None = Field(default=None, max_length=1500)
    language: str = Field(default="en", max_length=16)
    provider: str | None = Field(default=None, max_length=64)


class JobManualUpdateRequest(BaseModel):
    """Payload for manual structured edits (creates a new immutable version)."""

    title: str | None = Field(default=None, min_length=2, max_length=300)
    summary: str | None = Field(default=None, min_length=20)
    responsibilities: list[str] | None = None
    required_qualifications: list[str] | None = None
    preferred_qualifications: list[str] | None = None
    skills: list[str] | None = None
    employment_type: str | None = Field(default=None, max_length=40)
    work_arrangement: str | None = Field(default=None, max_length=40)
    location: str | None = Field(default=None, max_length=300)
    salary_min: float | None = Field(default=None, ge=0)
    salary_max: float | None = Field(default=None, ge=0)
    salary_currency: str | None = Field(default=None, max_length=10)
    benefits: list[str] | None = None
    application_instructions: str | None = None
    disclaimer: str | None = None


class JobDuplicateCheckRequest(BaseModel):
    """Optional override payload for duplicate check."""

    title: str | None = None
    location: str | None = None


class JobGenerationRequestOut(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    job_id: uuid.UUID | None
    requested_by: uuid.UUID | None
    provider: str
    model: str
    request_status: str
    idempotency_key: str
    error_details: str | None
    created_at: datetime
    completed_at: datetime | None

    model_config = {"from_attributes": True}


class JobQualityEvaluationOut(BaseModel):
    id: uuid.UUID
    job_version_id: uuid.UUID
    overall_score: int
    criterion_scores: dict[str, int]
    warnings: list[str]
    improvement_suggestions: list[str]
    evaluated_at: datetime

    model_config = {"from_attributes": True}


class JobGenerationVersionOut(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    version_number: int
    structured_output: dict[str, Any]
    provenance_metadata: dict[str, Any]
    provider_metadata: dict[str, Any]
    prompt_version: str
    validation_result: dict[str, Any]
    quality_score: int
    created_by: uuid.UUID | None
    created_at: datetime

    model_config = {"from_attributes": True}


class JobOut(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    title: str
    normalized_title: str
    structured_data: dict[str, Any]
    employment_type: str
    work_arrangement: str
    location: str
    status: str
    current_version_number: int
    created_by: uuid.UUID | None
    updated_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class JobListResponse(BaseModel):
    items: list[JobOut]
    total: int
    limit: int
    offset: int


class JobGenerateResponse(BaseModel):
    job: JobOut
    generation_request: JobGenerationRequestOut
    version: JobGenerationVersionOut
    quality_evaluation: JobQualityEvaluationOut
    duplicate_warnings: list[dict[str, Any]] = Field(default_factory=list)
    idempotent_replay: bool = False


class JobDetailResponse(BaseModel):
    job: JobOut
    current_version: JobGenerationVersionOut | None = None
    quality_evaluation: JobQualityEvaluationOut | None = None


class JobValidationResponse(BaseModel):
    job: JobOut
    validation_result: dict[str, Any]
    quality_evaluation: JobQualityEvaluationOut
