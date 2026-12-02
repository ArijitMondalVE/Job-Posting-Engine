"""Pydantic schemas for Phase 11 Analytics, System Monitoring, Alerts & Reports."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class AlertActionRequest(BaseModel):
    comment: str | None = Field(default=None, max_length=1000)


class SystemAlertOut(BaseModel):
    id: uuid.UUID
    fingerprint: str
    alert_type: str
    severity: str
    status: str
    title: str
    description: str
    company_id: uuid.UUID | None
    source_type: str | None
    source_id: str | None
    occurrence_count: int
    first_occurred_at: datetime
    last_occurred_at: datetime
    acknowledged_by: uuid.UUID | None
    acknowledged_at: datetime | None
    resolved_by: uuid.UUID | None
    resolved_at: datetime | None

    model_config = {"from_attributes": True}


class GenerateReportRequest(BaseModel):
    report_type: str = Field(..., max_length=64)
    company_id: uuid.UUID | None = None
    filters: dict[str, Any] = Field(default_factory=dict)


class ReportExecutionOut(BaseModel):
    id: uuid.UUID
    scheduled_report_id: uuid.UUID | None
    report_type: str
    output_format: str
    company_id: uuid.UUID | None
    status: str
    row_count: int
    generated_by: uuid.UUID | None
    expires_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class CreateScheduledReportRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    report_type: str = Field(..., max_length=64)
    frequency: str = Field(default="WEEKLY", max_length=32)
    timezone: str = Field(default="UTC", max_length=64)
    company_id: uuid.UUID | None = None
    filters: dict[str, Any] = Field(default_factory=dict)
    recipient_user_ids: list[str] = Field(default_factory=list)


class UpdateScheduledReportRequest(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    frequency: str | None = Field(default=None, max_length=32)
    timezone: str | None = Field(default=None, max_length=64)
    filters: dict[str, Any] | None = None


class ScheduledReportOut(BaseModel):
    id: uuid.UUID
    name: str
    report_type: str
    output_format: str
    frequency: str
    timezone: str
    company_id: uuid.UUID | None
    status: str
    last_executed_at: datetime | None
    next_execution_at: datetime | None
    created_by: uuid.UUID | None
    created_at: datetime

    model_config = {"from_attributes": True}
