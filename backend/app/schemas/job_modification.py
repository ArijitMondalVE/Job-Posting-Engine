"""Pydantic schemas for AI Job Modification, Remote Eligibility, and Version Comparison."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class CreateModificationRequest(BaseModel):
    proposal_type: str = Field(..., max_length=64)
    instructions: str | None = Field(default=None, max_length=2000)
    target_work_arrangement: str | None = Field(default=None, max_length=40)
    source_version_number: int | None = Field(default=None, ge=1)
    company_policy_permits_target: bool | None = None
    eligible_regions: list[str] | None = None
    user_confirmed_inputs: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, max_length=128)
    provider: str | None = Field(default=None, max_length=64)


class OptimizeJobRequest(BaseModel):
    instructions: str | None = Field(default=None, max_length=2000)
    source_version_number: int | None = Field(default=None, ge=1)
    target_language: str | None = Field(default=None, max_length=16)
    user_confirmed_inputs: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, max_length=128)
    provider: str | None = Field(default=None, max_length=64)


class RegenerateModificationRequest(BaseModel):
    instructions: str | None = Field(default=None, max_length=2000)
    target_work_arrangement: str | None = Field(default=None, max_length=40)
    company_policy_permits_target: bool | None = None
    eligible_regions: list[str] | None = None
    provider: str | None = Field(default=None, max_length=64)


class ProposalDecisionRequest(BaseModel):
    comment: str | None = Field(default=None, max_length=1500)


class EvaluateRemoteEligibilityRequest(BaseModel):
    target_work_arrangement: str = Field(..., max_length=40)
    source_version_number: int | None = Field(default=None, ge=1)
    company_policy_permits: bool | None = None
    eligible_regions: list[str] | None = None
    physical_attendance_required: bool | None = None


class JobModificationProposalOut(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    job_id: uuid.UUID
    source_version_id: uuid.UUID
    accepted_version_id: uuid.UUID | None
    proposal_type: str
    status: str
    original_work_arrangement: str
    proposed_work_arrangement: str
    requested_changes: dict[str, Any]
    proposed_changes: dict[str, Any]
    provenance_data: dict[str, Any]
    validation_result: dict[str, Any]
    quality_score: int
    ai_provider: str
    ai_model: str
    idempotency_key: str
    created_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None

    model_config = {"from_attributes": True}


class JobModificationCreateResponse(BaseModel):
    proposal: JobModificationProposalOut
    idempotent_replay: bool = False


class JobModificationAcceptResponse(BaseModel):
    proposal: JobModificationProposalOut
    new_version_id: uuid.UUID
    new_version_number: int
    job_status: str


class JobModificationActionOut(BaseModel):
    id: uuid.UUID
    proposal_id: uuid.UUID
    actor_id: uuid.UUID | None
    action_type: str
    previous_status: str | None
    new_status: str
    comment: str | None
    action_metadata: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class RemoteEligibilityEvaluationOut(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    job_id: uuid.UUID
    source_version_id: uuid.UUID
    target_work_arrangement: str
    result: str
    criteria_results: dict[str, Any]
    evidence_references: list[str]
    missing_information: list[str]
    warnings: list[str]
    blocking_reasons: list[str]
    evaluator_version: str
    evaluated_by: uuid.UUID | None
    created_at: datetime

    model_config = {"from_attributes": True}


class JobVersionComparisonOut(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    source_version_id: uuid.UUID
    target_version_id: uuid.UUID
    comparison_data: dict[str, Any]
    material_change_summary: dict[str, Any]
    created_by: uuid.UUID | None
    created_at: datetime

    model_config = {"from_attributes": True}
