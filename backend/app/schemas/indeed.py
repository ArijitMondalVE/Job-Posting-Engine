import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class PartnerConfigResponse(BaseModel):
    id: uuid.UUID
    integration_name: str
    environment: str
    partner_status: str
    application_status: str
    developer_agreement_status: str
    job_sync_service_status: str
    indeed_apply_status: str
    api_base_url: str
    enabled: bool
    production_publishing_enabled: bool
    last_health_check_at: datetime | None = None


class EmployerMappingCreateRequest(BaseModel):
    indeed_employer_id: str = Field(min_length=2, max_length=128)
    employer_display_name: str = Field(min_length=2, max_length=300)
    employer_type: str = Field(default="DIRECT_EMPLOYER", pattern="^(DIRECT_EMPLOYER|STAFFING_AGENCY)$")
    mapping_source: str = Field(default="MANUAL_REVIEW", min_length=2, max_length=64)
    approve: bool = False


class EmployerMappingResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    internal_employer_reference: str
    indeed_employer_id: str
    employer_display_name: str
    employer_type: str
    mapping_status: str
    mapping_source: str
    approved_by: uuid.UUID | None = None
    approved_at: datetime | None = None
    created_at: datetime


class SubscriptionUpdateRequest(BaseModel):
    subscription_status: str = Field(
        pattern="^(NONE|TRIAL|ACTIVE_PAID|PAST_DUE|CANCELLED|SUSPENDED)$"
    )
    source_system: str = Field(default="MANUAL_BILLING_RECORD", min_length=2, max_length=64)
    source_reference: str | None = Field(default=None, max_length=255)


class SubscriptionResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    subscription_status: str
    source_system: str
    source_reference: str | None = None
    verified_at: datetime | None = None


class CareerSiteUpdateRequest(BaseModel):
    career_site_url: str = Field(min_length=8, max_length=500)
    domain_id: uuid.UUID | None = None
    publicly_accessible: bool = False
    is_job_source_of_truth: bool = False


class CareerSiteReadinessResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    domain_id: uuid.UUID | None = None
    career_site_url: str | None = None
    career_site_status: str
    ownership_verified: bool
    publicly_accessible: bool
    is_job_source_of_truth: bool
    last_checked_at: datetime | None = None
    last_validated_at: datetime | None = None
    validation_errors: list[str] = []


class EligibilityEvaluationResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    policy_version: str
    outcome: str
    failed_checks: list[str] = []
    warnings: list[str] = []
    missing_requirements: list[str] = []
    evaluated_by: uuid.UUID | None = None
    evaluated_at: datetime


class ClientIntegrationResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    integration_status: str
    opt_out_requested_at: datetime | None = None
    opt_out_reason: str | None = None
    disabled_at: datetime | None = None
    created_at: datetime


class OptOutRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


class SyncCheckpointResponse(BaseModel):
    id: uuid.UUID
    checkpoint_type: str
    last_successful_sync_at: datetime | None = None
    last_attempt_at: datetime | None = None
    last_error: str | None = None


class SyncEventResponse(BaseModel):
    id: uuid.UUID
    event_type: str
    event_status: str
    idempotency_key: str
    error_code: str | None = None
    error_summary: str | None = None
    created_at: datetime
    completed_at: datetime | None = None
