import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field


class VerificationResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    verification_reference: str
    verification_status: str
    verification_type: str
    registration_number_checked: str | None = None
    legal_name_checked: str | None = None
    company_status_checked: str | None = None
    registered_address_checked: str | None = None
    registry_data_snapshot: dict[str, Any] = {}
    verification_method: str
    verification_notes: str | None = None
    reviewed_by: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    created_at: datetime


class VerificationReviewRequest(BaseModel):
    decision: str = Field(pattern="^(VERIFIED|FAILED)$")
    reason: str = Field(min_length=3, max_length=1000)


class RepresentativeCreateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    business_email: EmailStr
    job_title: str = Field(min_length=2, max_length=150)
    phone_number: str | None = Field(default=None, max_length=50)
    representative_type: str = Field(
        pattern="^(DIRECTOR|COMPANY_SECRETARY|AUTHORIZED_EMPLOYEE|LEGAL_REPRESENTATIVE|OTHER)$"
    )
    user_id: uuid.UUID | None = None


class RepresentativeUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    job_title: str | None = Field(default=None, min_length=2, max_length=150)
    phone_number: str | None = Field(default=None, max_length=50)


class RepresentativeReviewRequest(BaseModel):
    decision: str = Field(pattern="^(APPROVED|REJECTED)$")
    notes: str = Field(min_length=3, max_length=1000)


class RepresentativeResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    user_id: uuid.UUID | None = None
    full_name: str
    business_email: EmailStr
    job_title: str
    phone_number: str | None = None
    representative_type: str
    identity_verification_status: str
    authority_verification_status: str
    verification_notes: str | None = None
    reviewed_by: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    created_at: datetime


class DocumentResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    uploaded_by: uuid.UUID | None = None
    document_type: str
    original_filename: str
    mime_type: str
    file_size: int
    checksum_sha256: str
    document_status: str
    uploaded_at: datetime
    reviewed_by: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    rejection_reason: str | None = None
    expires_at: datetime | None = None


class DocumentReviewRequest(BaseModel):
    decision: str = Field(pattern="^(ACCEPTED|REJECTED)$")
    reason: str | None = Field(default=None, max_length=1000)


class DocumentAccessUrlResponse(BaseModel):
    access_url: str
    expires_in_seconds: int


class AuthorizationTemplateResponse(BaseModel):
    version: str
    legal_notice: str
    consent_text: str
    scopes: list[dict[str, str]]


class AuthorizationRequestCreate(BaseModel):
    representative_id: uuid.UUID
    selected_scopes: list[str] = Field(min_length=1)
    consent_accepted: bool
    consent_version: str = Field(min_length=1, max_length=32)


class AuthorizationReviewRequest(BaseModel):
    decision: str = Field(pattern="^(APPROVED|REJECTED)$")
    notes: str = Field(min_length=3, max_length=1000)


class RevokeRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


class AuthorizationScopeResponse(BaseModel):
    id: uuid.UUID
    scope_code: str
    is_granted: bool
    granted_at: datetime | None = None
    revoked_at: datetime | None = None


class AuthorizationResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    representative_id: uuid.UUID
    authorization_reference: str
    authorization_status: str
    authorization_version: str
    authorization_method: str
    review_notes: str | None = None
    reviewed_by: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    authorized_at: datetime | None = None
    revoked_at: datetime | None = None
    revocation_reason: str | None = None
    scopes: list[AuthorizationScopeResponse] = []
    created_at: datetime


class ConsentResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    representative_id: uuid.UUID
    authorization_id: uuid.UUID
    consent_type: str
    consent_version: str
    consent_status: str
    consent_text_snapshot: str
    accepted_at: datetime | None = None
    withdrawn_at: datetime | None = None
    withdrawal_reason: str | None = None
    created_at: datetime


class OnboardingChecklistUpdateRequest(BaseModel):
    notes: str | None = Field(default=None, max_length=1000)


class OnboardingResponse(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    onboarding_reference: str
    onboarding_status: str
    assigned_to: uuid.UUID | None = None
    checklist_json: dict[str, bool]
    started_at: datetime | None = None
    completed_at: datetime | None = None
    completion_notes: str | None = None


class CompanyActivateRequest(BaseModel):
    payment_verified: bool
    reason: str = Field(min_length=3, max_length=1000)


class AuditTimelineItem(BaseModel):
    id: uuid.UUID
    actor_user_id: uuid.UUID | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    timestamp: datetime
    metadata_json: dict[str, Any] = {}
