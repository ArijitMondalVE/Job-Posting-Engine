"""Pydantic schemas for Automation Orchestration APIs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class WorkflowStepInput(BaseModel):
    step_key: str = Field(..., min_length=1, max_length=80)
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    handler_type: str = Field(..., max_length=64)
    configuration: dict[str, Any] = Field(default_factory=dict)
    dependencies: list[str] = Field(default_factory=list)
    execution_order: int = Field(default=1, ge=1)
    timeout_seconds: int = Field(default=120, ge=5, le=3600)
    retry_policy: dict[str, Any] = Field(default_factory=dict)
    is_required: bool = True
    requires_human_approval: bool = False


class CreateWorkflowRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    slug: str = Field(..., min_length=2, max_length=120)
    description: str | None = None
    workflow_type: str = Field(..., max_length=64)
    trigger_type: str = Field(default="MANUAL", max_length=40)
    configuration: dict[str, Any] = Field(default_factory=dict)
    steps: list[WorkflowStepInput] = Field(..., min_length=1)


class UpdateWorkflowRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    description: str | None = None
    trigger_type: str = Field(default="MANUAL", max_length=40)
    configuration: dict[str, Any] = Field(default_factory=dict)
    steps: list[WorkflowStepInput] = Field(..., min_length=1)


class WorkflowStepDefinitionOut(BaseModel):
    id: uuid.UUID
    step_key: str
    name: str
    description: str | None
    handler_type: str
    configuration: dict[str, Any]
    dependencies: list[str]
    execution_order: int
    timeout_seconds: int
    retry_policy: dict[str, Any]
    is_required: bool
    requires_human_approval: bool

    model_config = {"from_attributes": True}


class WorkflowDefinitionOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    description: str | None
    workflow_type: str
    version: int
    status: str
    configuration: dict[str, Any]
    trigger_type: str
    created_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    steps: list[WorkflowStepDefinitionOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class ExecuteWorkflowRequest(BaseModel):
    company_id: uuid.UUID | None = None
    input_data: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, max_length=128)
    run_immediately: bool = True


class WorkflowStepExecutionOut(BaseModel):
    id: uuid.UUID
    workflow_execution_id: uuid.UUID
    step_definition_id: uuid.UUID
    step_key: str
    handler_type: str
    status: str
    input_data: dict[str, Any]
    output_data: dict[str, Any]
    error_code: str | None
    error_message: str | None
    attempt_count: int
    max_attempts: int
    started_at: datetime | None
    completed_at: datetime | None
    next_retry_at: datetime | None

    model_config = {"from_attributes": True}


class WorkflowExecutionOut(BaseModel):
    id: uuid.UUID
    workflow_definition_id: uuid.UUID
    workflow_definition_version: int
    company_id: uuid.UUID | None
    triggered_by: uuid.UUID | None
    trigger_type: str
    trigger_reference: str | None
    status: str
    input_data: dict[str, Any]
    result_data: dict[str, Any]
    current_step_key: str | None
    correlation_id: str
    idempotency_key: str
    started_at: datetime | None
    completed_at: datetime | None
    paused_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class WorkflowExecuteResponse(BaseModel):
    execution: WorkflowExecutionOut
    idempotent_replay: bool = False


class WorkflowApprovalOut(BaseModel):
    id: uuid.UUID
    workflow_execution_id: uuid.UUID
    workflow_step_execution_id: uuid.UUID
    company_id: uuid.UUID | None
    approval_type: str
    requested_by: uuid.UUID | None
    assigned_to: uuid.UUID | None
    status: str
    approval_context: dict[str, Any]
    comment: str | None
    decided_by: uuid.UUID | None
    decided_at: datetime | None
    expires_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class WorkflowApprovalDecisionRequest(BaseModel):
    comment: str | None = Field(default=None, max_length=1500)


class CreateScheduleRequest(BaseModel):
    workflow_definition_id: uuid.UUID
    company_id: uuid.UUID | None = None
    name: str = Field(..., min_length=2, max_length=200)
    schedule_type: str = Field(default="RECURRING", max_length=32)
    cron_expression: str | None = Field(default=None, max_length=120)
    interval_seconds: int | None = Field(default=3600, ge=60)
    timezone: str = Field(default="UTC", max_length=64)
    input_data: dict[str, Any] = Field(default_factory=dict)
    next_run_at: datetime | None = None


class UpdateScheduleRequest(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    cron_expression: str | None = Field(default=None, max_length=120)
    interval_seconds: int | None = Field(default=None, ge=60)
    timezone: str | None = Field(default=None, max_length=64)
    input_data: dict[str, Any] | None = None


class WorkflowScheduleOut(BaseModel):
    id: uuid.UUID
    workflow_definition_id: uuid.UUID
    company_id: uuid.UUID | None
    name: str
    schedule_type: str
    cron_expression: str | None
    interval_seconds: int | None
    timezone: str
    status: str
    input_data: dict[str, Any]
    next_run_at: datetime | None
    last_run_at: datetime | None
    created_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class WorkflowEventOut(BaseModel):
    id: uuid.UUID
    event_type: str
    aggregate_type: str
    aggregate_id: str
    company_id: uuid.UUID | None
    payload: dict[str, Any]
    correlation_id: str
    idempotency_key: str
    occurred_at: datetime
    processed_at: datetime | None
    processing_status: str
    retry_count: int

    model_config = {"from_attributes": True}
