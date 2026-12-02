import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Domain(Base):
    """Company-owned or authorized domain managed by the platform."""

    __tablename__ = "domains"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    domain_name: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_domain_name: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )
    registrar_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    registrar_domain_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    dns_provider: Mapped[str | None] = mapped_column(String(100), nullable=True)
    dns_zone_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    domain_status: Mapped[str] = mapped_column(
        String(48), index=True, default="OWNERSHIP_VERIFICATION_REQUIRED", nullable=False
    )
    ownership_verification_status: Mapped[str] = mapped_column(
        String(32), index=True, default="PENDING", nullable=False
    )
    management_status: Mapped[str] = mapped_column(
        String(32), default="UNMANAGED", nullable=False
    )
    registered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_registry_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_dns_checked_at: Mapped[datetime | None] = mapped_column(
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


class DomainOwnershipVerification(Base):
    """Cryptographic DNS TXT challenge for proving domain ownership."""

    __tablename__ = "domain_ownership_verifications"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    domain_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("domains.id", ondelete="CASCADE"), index=True, nullable=False
    )
    verification_method: Mapped[str] = mapped_column(String(32), default="DNS_TXT", nullable=False)
    challenge_token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    challenge_value: Mapped[str] = mapped_column(String(255), nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(32), index=True, default="PENDING", nullable=False
    )
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )


class DomainProviderConnection(Base):
    """Authorized registrar, DNS, or email provider connection (stores opaque secret ref)."""

    __tablename__ = "domain_provider_connections"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    domain_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("domains.id", ondelete="CASCADE"), index=True, nullable=False
    )
    provider_type: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_name: Mapped[str] = mapped_column(String(100), nullable=False)
    external_account_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    connection_status: Mapped[str] = mapped_column(
        String(32), index=True, default="CONNECTED", nullable=False
    )
    credential_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    granted_permissions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    connected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    disconnected_at: Mapped[datetime | None] = mapped_column(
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


class DNSRecord(Base):
    """Synchronized DNS record snapshot for a domain."""

    __tablename__ = "dns_records"
    __table_args__ = (
        UniqueConstraint(
            "domain_id",
            "record_type",
            "record_name",
            "record_value",
            name="uq_dns_records_domain_type_name_val",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    domain_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("domains.id", ondelete="CASCADE"), index=True, nullable=False
    )
    provider_record_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    record_type: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    record_name: Mapped[str] = mapped_column(String(255), nullable=False)
    record_value: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ttl: Mapped[int] = mapped_column(Integer, default=3600, nullable=False)
    proxied: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="PROVIDER_SYNC", nullable=False)
    managed_by_platform: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    record_status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    last_synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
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


class DNSChangePlan(Base):
    """Controlled, approvable, idempotent DNS change plan with rollback state."""

    __tablename__ = "dns_change_plans"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    domain_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("domains.id", ondelete="CASCADE"), index=True, nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    plan_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    purpose: Mapped[str] = mapped_column(String(255), nullable=False)
    change_status: Mapped[str] = mapped_column(
        String(32), index=True, default="PENDING_APPROVAL", nullable=False
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rollback_plan: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    failure_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    items: Mapped[list["DNSChangeItem"]] = relationship(
        back_populates="change_plan", cascade="all, delete-orphan", lazy="selectin"
    )


class DNSChangeItem(Base):
    """Individual DNS record mutation inside a DNSChangePlan."""

    __tablename__ = "dns_change_items"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    change_plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("dns_change_plans.id", ondelete="CASCADE"), index=True, nullable=False
    )
    operation: Mapped[str] = mapped_column(String(16), nullable=False)
    record_type: Mapped[str] = mapped_column(String(16), nullable=False)
    record_name: Mapped[str] = mapped_column(String(255), nullable=False)
    previous_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    proposed_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    previous_ttl: Mapped[int | None] = mapped_column(Integer, nullable=True)
    proposed_ttl: Mapped[int | None] = mapped_column(Integer, nullable=True)
    previous_priority: Mapped[int | None] = mapped_column(Integer, nullable=True)
    proposed_priority: Mapped[int | None] = mapped_column(Integer, nullable=True)
    item_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    change_plan: Mapped["DNSChangePlan"] = relationship(back_populates="items")


class EmailDomainConfiguration(Base):
    """Domain-level business email DNS & verification status (mailboxes deferred)."""

    __tablename__ = "email_domain_configurations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    domain_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("domains.id", ondelete="CASCADE"), index=True, nullable=False
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    email_provider: Mapped[str] = mapped_column(String(100), nullable=False)
    configuration_status: Mapped[str] = mapped_column(
        String(32), index=True, default="NOT_CONFIGURED", nullable=False
    )
    provider_domain_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mx_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    spf_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    dkim_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    dmarc_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(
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
