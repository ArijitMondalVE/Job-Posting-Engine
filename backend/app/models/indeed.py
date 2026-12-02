import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class IndeedPartnerConfig(Base):
    """Global Indeed ATS Partner integration configuration (sandbox vs production)."""

    __tablename__ = "indeed_partner_configs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    integration_name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    environment: Mapped[str] = mapped_column(String(32), default="sandbox", nullable=False)
    partner_status: Mapped[str] = mapped_column(
        String(32), default="NOT_CONFIGURED", nullable=False
    )
    application_status: Mapped[str] = mapped_column(
        String(32), default="NOT_CONFIGURED", nullable=False
    )
    developer_agreement_status: Mapped[str] = mapped_column(
        String(32), default="NOT_REQUESTED", nullable=False
    )
    job_sync_service_status: Mapped[str] = mapped_column(
        String(32), default="NOT_REQUESTED", nullable=False
    )
    indeed_apply_status: Mapped[str] = mapped_column(
        String(32), default="NOT_REQUESTED", nullable=False
    )
    partner_account_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    client_id_secret_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    client_secret_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    api_base_url: Mapped[str] = mapped_column(
        String(500), default="https://apis.indeed.com/graphql", nullable=False
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    production_publishing_enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    last_health_check_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class IndeedEmployerMapping(Base):
    """Maps an internal verified company to an Indeed employer entity ID."""

    __tablename__ = "indeed_employer_mappings"
    __table_args__ = (
        UniqueConstraint("indeed_employer_id", name="uq_indeed_employer_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    internal_employer_reference: Mapped[str] = mapped_column(String(128), nullable=False)
    indeed_employer_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    employer_display_name: Mapped[str] = mapped_column(String(300), nullable=False)
    employer_type: Mapped[str] = mapped_column(
        String(40), default="DIRECT_EMPLOYER", nullable=False
    )
    mapping_status: Mapped[str] = mapped_column(
        String(32), index=True, default="PENDING", nullable=False
    )
    mapping_source: Mapped[str] = mapped_column(String(64), default="MANUAL_REVIEW", nullable=False)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class IndeedCommercialSubscription(Base):
    """Explicit auditable commercial subscription status for Indeed eligibility."""

    __tablename__ = "indeed_commercial_subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    subscription_status: Mapped[str] = mapped_column(
        String(32), index=True, default="NONE", nullable=False
    )
    source_system: Mapped[str] = mapped_column(String(64), default="MANUAL_BILLING_RECORD", nullable=False)
    source_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class IndeedEligibilityEvaluation(Base):
    """Stored audit history of company Indeed eligibility evaluations."""

    __tablename__ = "indeed_eligibility_evaluations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    policy_version: Mapped[str] = mapped_column(String(32), default="2026-12.v1", nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    failed_checks: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    missing_requirements: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    evaluated_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class IndeedCareerSiteReadiness(Base):
    """Tracks career-site URL accessibility and source-of-truth readiness."""

    __tablename__ = "indeed_career_site_readiness"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    domain_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("domains.id", ondelete="SET NULL"), nullable=True
    )
    career_site_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    career_site_status: Mapped[str] = mapped_column(
        String(32), default="NOT_CONFIGURED", nullable=False
    )
    ownership_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    publicly_accessible: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_job_source_of_truth: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_validated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    validation_errors: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class IndeedClientIntegration(Base):
    """Per-company Indeed integration & opt-out lifecycle status."""

    __tablename__ = "indeed_client_integrations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    integration_status: Mapped[str] = mapped_column(
        String(32), index=True, default="PENDING", nullable=False
    )
    opt_out_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    opt_out_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class IndeedJobMapping(Base):
    """Synchronization mapping contract for future Phase 8 job publishing."""

    __tablename__ = "indeed_job_mappings"
    __table_args__ = (
        UniqueConstraint("company_id", "sourced_posting_id", name="uq_indeed_company_sourced_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    internal_job_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True, nullable=True)
    indeed_employer_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    indeed_job_posting_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    sourced_posting_id: Mapped[str] = mapped_column(String(128), nullable=False)
    job_sync_status: Mapped[str] = mapped_column(
        String(32), index=True, default="NOT_SUBMITTED", nullable=False
    )
    last_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class IndeedSyncCheckpoint(Base):
    """Tracks synchronization checkpoints per company integration."""

    __tablename__ = "indeed_sync_checkpoints"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    integration_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("indeed_client_integrations.id", ondelete="CASCADE"), nullable=False
    )
    checkpoint_type: Mapped[str] = mapped_column(String(64), nullable=False)
    last_successful_sync_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    cursor_or_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class IndeedSyncEvent(Base):
    """Idempotent synchronization event & reconciliation log."""

    __tablename__ = "indeed_sync_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    internal_job_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    indeed_job_mapping_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("indeed_job_mappings.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    event_status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    request_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    response_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
