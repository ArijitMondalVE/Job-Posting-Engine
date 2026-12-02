"""Pydantic schemas for Job Approval and Controlled Publishing APIs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class SubmitApprovalRequest(BaseModel):
    version_number: int | None = Field(default=None, ge=1)
    submission_note: str | None = Field(default=None, max_length=1500)
    assigned_reviewer_id: uuid.UUID | None = None


class AssignReviewerRequest(BaseModel):
    reviewer_id: uuid.UUID


class ApprovalDecisionRequest(BaseModel):
    comment: str | None = Field(default=None, max_length=2000)


class WithdrawApprovalRequest(BaseModel):
    comment: str | None = Field(default=None, max_length=1000)


class JobApprovalOut(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    job_version_id: uuid.UUID
    company_id: uuid.UUID
    submitted_by: uuid.UUID
    assigned_reviewer_id: uuid.UUID | None
    reviewed_by: uuid.UUID | None
    approval_status: str
    submission_note: str | None
    reviewer_comment: str | None
    quality_score_snapshot: int
    validation_snapshot: dict[str, Any]
    submitted_at: datetime
    reviewed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class JobApprovalActionOut(BaseModel):
    id: uuid.UUID
    approval_id: uuid.UUID
    job_id: uuid.UUID
    job_version_id: uuid.UUID
    actor_id: uuid.UUID | None
    action: str
    previous_status: str | None
    new_status: str
    comment: str | None
    action_metadata: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class JobApprovalListResponse(BaseModel):
    items: list[JobApprovalOut]
    total: int
    limit: int
    offset: int


class PublishingEligibilityRequest(BaseModel):
    version_number: int | None = Field(default=None, ge=1)
    target_provider: str | None = Field(default=None, max_length=32)


class PublishingEligibilityOut(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    job_id: uuid.UUID
    job_version_id: uuid.UUID
    outcome: str
    checks: dict[str, Any]
    failure_reasons: list[str]
    warnings: list[str]
    remediation_actions: list[str]
    evaluated_by: uuid.UUID | None
    evaluated_at: datetime

    model_config = {"from_attributes": True}


class CreatePublishingRequestPayload(BaseModel):
    version_number: int | None = Field(default=None, ge=1)
    operation: str = Field(default="PUBLISH", max_length=32)
    confirmed_by_user: bool = False
    idempotency_key: str | None = Field(default=None, max_length=128)
    provider: str | None = Field(default=None, max_length=64)


class ExpireJobRequestPayload(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)
    provider: str | None = Field(default=None, max_length=64)


class JobPublishingAttemptOut(BaseModel):
    id: uuid.UUID
    publishing_request_id: uuid.UUID
    attempt_number: int
    provider: str
    environment: str
    request_reference: str
    response_reference: str | None
    status: str
    started_at: datetime
    completed_at: datetime | None
    error_category: str | None
    safe_error_details: str | None

    model_config = {"from_attributes": True}


class JobPublishingEventOut(BaseModel):
    id: uuid.UUID
    publishing_request_id: uuid.UUID
    job_id: uuid.UUID
    company_id: uuid.UUID
    event_type: str
    event_status: str
    details: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class JobPublishingRequestOut(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    job_version_id: uuid.UUID
    company_id: uuid.UUID
    approval_id: uuid.UUID | None
    requested_by: uuid.UUID | None
    provider: str
    environment: str
    operation: str
    request_status: str
    idempotency_key: str
    attempt_count: int
    provider_reference: str | None
    sourced_posting_id: str | None
    mapping_version: str
    confirmed_by_user: bool
    error_code: str | None
    error_message_safe: str | None
    requested_at: datetime
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class JobPublishingExecuteResponse(BaseModel):
    publishing_request: JobPublishingRequestOut
    idempotent_replay: bool = False


class JobPublishingRequestListResponse(BaseModel):
    items: list[JobPublishingRequestOut]
    total: int
    limit: int
    offset: int


class JobPublishingStatusResponse(BaseModel):
    job_id: uuid.UUID
    job_status: str
    current_version_number: int
    latest_request: JobPublishingRequestOut | None = None
    attempts: list[JobPublishingAttemptOut] = Field(default_factory=list)
    events: list[JobPublishingEventOut] = Field(default_factory=list)
