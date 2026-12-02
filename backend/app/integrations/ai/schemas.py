"""Provider-independent schemas for AI job generation."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AICompanyContext(BaseModel):
    """Sanitized, verified company context passed into prompt construction."""

    company_id: str
    company_name: str
    verified_domain: str | None = None
    industry: str | None = None
    country: str | None = None
    city: str | None = None
    state: str | None = None
    website_url: str | None = None
    description: str | None = None
    allowed_facts: dict[str, Any] = Field(default_factory=dict)


class AIJobGenerationInput(BaseModel):
    """Normalized user + company input for AI job generation."""

    company_context: AICompanyContext
    role_title: str = Field(..., min_length=2, max_length=255)
    department: str | None = None
    employment_type: str = "FULL_TIME"
    workplace_type: str = "ONSITE"
    seniority_level: str | None = None
    location: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    benefits: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    responsibilities_seed: list[str] = Field(default_factory=list)
    qualifications_seed: list[str] = Field(default_factory=list)
    tone: str = "professional"
    target_length: str = "standard"
    additional_instructions: str | None = None
    language: str = "en"


class AIGeneratedJobOutput(BaseModel):
    """Strict structured output returned by any AI provider."""

    title: str = Field(..., min_length=2, max_length=255)
    summary: str = Field(..., min_length=20)
    responsibilities: list[str] = Field(default_factory=list)
    required_qualifications: list[str] = Field(default_factory=list)
    preferred_qualifications: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    employment_type: str = "FULL_TIME"
    workplace_type: str = "ONSITE"
    location: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    benefits: list[str] = Field(default_factory=list)
    application_instructions: str | None = None
    disclaimer: str | None = None
    source_facts_used: list[str] = Field(default_factory=list)


class AIProviderResponse(BaseModel):
    """Envelope returned by an AIProvider implementation."""

    output: AIGeneratedJobOutput
    provider_name: str
    model_name: str
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    latency_ms: int = 0
    raw_metadata: dict[str, Any] = Field(default_factory=dict)
