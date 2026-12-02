import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DomainCreateRequest(BaseModel):
    domain_name: str = Field(min_length=3, max_length=255)
    registrar_name: str | None = Field(default=None, max_length=100)


class DomainResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    domain_name: str
    normalized_domain_name: str
    registrar_name: str | None = None
    dns_provider: str | None = None
    domain_status: str
    ownership_verification_status: str
    management_status: str
    last_dns_checked_at: datetime | None = None
    created_at: datetime


class OwnershipChallengeResponse(BaseModel):
    id: uuid.UUID
    domain_id: uuid.UUID
    verification_method: str
    challenge_value: str
    verification_status: str
    expires_at: datetime
    verified_at: datetime | None = None
    attempt_count: int
    failure_reason: str | None = None


class OwnershipCheckRequest(BaseModel):
    observed_txt_records: list[str] | None = None


class ProviderConnectRequest(BaseModel):
    provider_type: str = Field(pattern="^(REGISTRAR|DNS|EMAIL)$")
    provider_name: str = Field(min_length=2, max_length=100)
    api_token: str = Field(default="", max_length=512)
    external_account_reference: str | None = Field(default=None, max_length=255)


class ProviderConnectionResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    domain_id: uuid.UUID
    provider_type: str
    provider_name: str
    external_account_reference: str | None = None
    connection_status: str
    granted_permissions: list[str]
    connected_at: datetime
    last_checked_at: datetime | None = None
    disconnected_at: datetime | None = None


class DNSRecordResponse(BaseModel):
    id: uuid.UUID
    domain_id: uuid.UUID
    record_type: str
    record_name: str
    record_value: str
    priority: int | None = None
    ttl: int
    proxied: bool
    source: str
    managed_by_platform: bool
    record_status: str
    last_synced_at: datetime


class DNSSyncResponse(BaseModel):
    records: list[DNSRecordResponse]
    warnings: list[str]


class DNSChangeItemInput(BaseModel):
    operation: str = Field(pattern="^(CREATE|UPDATE|DELETE)$")
    record_type: str = Field(pattern="^(A|AAAA|CNAME|MX|TXT|NS|SRV|CAA)$")
    record_name: str = Field(min_length=1, max_length=255)
    proposed_value: str | None = None
    proposed_ttl: int = Field(default=3600, ge=60, le=86400)
    proposed_priority: int | None = None
    previous_value: str | None = None


class DNSChangePlanCreateRequest(BaseModel):
    purpose: str = Field(min_length=3, max_length=255)
    idempotency_key: str = Field(min_length=4, max_length=128)
    items: list[DNSChangeItemInput] = Field(min_length=1)


class DNSChangePlanApproveRequest(BaseModel):
    confirm_destructive: bool = False


class DNSChangeItemResponse(BaseModel):
    id: uuid.UUID
    operation: str
    record_type: str
    record_name: str
    previous_value: str | None = None
    proposed_value: str | None = None
    previous_ttl: int | None = None
    proposed_ttl: int | None = None
    previous_priority: int | None = None
    proposed_priority: int | None = None
    item_status: str
    error_message: str | None = None


class DNSChangePlanResponse(BaseModel):
    id: uuid.UUID
    domain_id: uuid.UUID
    company_id: uuid.UUID
    plan_reference: str
    purpose: str
    change_status: str
    created_by: uuid.UUID | None = None
    approved_by: uuid.UUID | None = None
    approved_at: datetime | None = None
    applied_at: datetime | None = None
    completed_at: datetime | None = None
    rollback_plan: dict[str, Any] = {}
    failure_summary: str | None = None
    items: list[DNSChangeItemResponse] = []
    created_at: datetime


class EmailConfigCreateRequest(BaseModel):
    email_provider: str = Field(default="mock_email", min_length=2, max_length=100)


class EmailConfigResponse(BaseModel):
    id: uuid.UUID
    domain_id: uuid.UUID
    company_id: uuid.UUID
    email_provider: str
    configuration_status: str
    provider_domain_reference: str | None = None
    mx_verified: bool
    spf_verified: bool
    dkim_verified: bool
    dmarc_verified: bool
    last_checked_at: datetime | None = None
    created_at: datetime


class EmailConfigCreateResponse(BaseModel):
    configuration: EmailConfigResponse
    dns_change_plan: DNSChangePlanResponse


class DisconnectRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)
