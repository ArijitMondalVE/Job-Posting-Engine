import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class CompanyVerification(Base):
    """Stores official registry & manual verification attempts and history."""

    __tablename__ = "company_verifications"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    verification_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(32), index=True, default="PENDING", nullable=False
    )
    verification_type: Mapped[str] = mapped_column(
        String(32), default="OFFICIAL_REGISTRY", nullable=False
    )
    registry_source_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("registry_sources.id", ondelete="SET NULL"), nullable=True
    )
    registration_number_checked: Mapped[str | None] = mapped_column(String(100), nullable=True)
    legal_name_checked: Mapped[str | None] = mapped_column(String(300), nullable=True)
    company_status_checked: Mapped[str | None] = mapped_column(String(64), nullable=True)
    registered_address_checked: Mapped[str | None] = mapped_column(Text, nullable=True)
    registry_data_snapshot: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    registry_data_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    verification_method: Mapped[str] = mapped_column(String(64), nullable=False)
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class CompanyRepresentative(Base):
    """Person claiming authority to represent a client company."""

    __tablename__ = "company_representatives"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    business_email: Mapped[str] = mapped_column(String(320), nullable=False)
    job_title: Mapped[str] = mapped_column(String(150), nullable=False)
    phone_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    representative_type: Mapped[str] = mapped_column(String(40), nullable=False)
    identity_verification_status: Mapped[str] = mapped_column(
        String(32), default="PENDING", nullable=False
    )
    authority_verification_status: Mapped[str] = mapped_column(
        String(32), index=True, default="PENDING", nullable=False
    )
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class CompanyAuthorization(Base):
    """Formal client authorization record with explicit scopes."""

    __tablename__ = "company_authorizations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    representative_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("company_representatives.id", ondelete="RESTRICT"), nullable=False
    )
    authorization_reference: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False
    )
    authorization_status: Mapped[str] = mapped_column(
        String(32), index=True, default="PENDING", nullable=False
    )
    authorization_version: Mapped[str] = mapped_column(String(32), nullable=False)
    authorization_method: Mapped[str] = mapped_column(
        String(64), default="PORTAL_SUBMISSION", nullable=False
    )
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    authorized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    revocation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    scopes: Mapped[list["AuthorizationScope"]] = relationship(
        back_populates="authorization", cascade="all, delete-orphan", lazy="selectin"
    )


class AuthorizationScope(Base):
    """Independent permission scope granted or revoked under an authorization."""

    __tablename__ = "authorization_scopes"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    authorization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("company_authorizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    scope_code: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    is_granted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )

    authorization: Mapped["CompanyAuthorization"] = relationship(back_populates="scopes")


class CompanyConsent(Base):
    """Versioned, immutable consent record with withdrawal tracking."""

    __tablename__ = "company_consents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    representative_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("company_representatives.id", ondelete="RESTRICT"), nullable=False
    )
    authorization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("company_authorizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    consent_type: Mapped[str] = mapped_column(String(64), nullable=False)
    consent_version: Mapped[str] = mapped_column(String(32), nullable=False)
    consent_status: Mapped[str] = mapped_column(
        String(32), index=True, default="ACCEPTED", nullable=False
    )
    consent_text_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    consent_document_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    withdrawal_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class CompanyDocument(Base):
    """Private company verification/authorization document metadata."""

    __tablename__ = "company_documents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    document_type: Mapped[str] = mapped_column(String(64), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(128), nullable=False)
    document_status: Mapped[str] = mapped_column(
        String(32), index=True, default="UPLOADED", nullable=False
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class CompanyOnboarding(Base):
    """Structured onboarding checklist and status for a company."""

    __tablename__ = "company_onboardings"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    onboarding_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    onboarding_status: Mapped[str] = mapped_column(
        String(32), index=True, default="NOT_STARTED", nullable=False
    )
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    checklist_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completion_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
