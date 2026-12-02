import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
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


class RegistrySource(Base):
    """Configured commercial register data source."""

    __tablename__ = "registry_sources"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    country_code: Mapped[str] = mapped_column(String(2), index=True, nullable=False)
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)
    base_url: Mapped[str] = mapped_column(String(500), nullable=False)
    documentation_url: Mapped[str] = mapped_column(String(500), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    requires_api_key: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    rate_limit_configuration: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )


class Company(Base):
    """Discovered registered company normalized from a commercial register."""

    __tablename__ = "companies"
    __table_args__ = (
        UniqueConstraint(
            "country_code",
            "source_id",
            "registration_number",
            name="uq_companies_country_source_regnum",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    legal_name: Mapped[str] = mapped_column(String(300), index=True, nullable=False)
    trading_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    registration_number: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    country_code: Mapped[str] = mapped_column(String(2), index=True, nullable=False)
    registered_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    region: Mapped[str | None] = mapped_column(String(120), nullable=True)
    country: Mapped[str | None] = mapped_column(String(120), nullable=True)
    company_status: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    company_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    incorporation_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    dissolution_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    industry_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    industry_description: Mapped[str | None] = mapped_column(String(300), nullable=True)
    website: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("registry_sources.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    source_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    registry_last_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    lifecycle_status: Mapped[str] = mapped_column(
        String(40), default="DISCOVERED", index=True, nullable=False
    )
    lifecycle_status_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    lifecycle_status_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )

    source: Mapped["RegistrySource"] = relationship(lazy="selectin")
    identifiers: Mapped[list["CompanyIdentifier"]] = relationship(
        back_populates="company", cascade="all, delete-orphan", lazy="selectin"
    )
    registry_records: Mapped[list["CompanyRegistryRecord"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )


class CompanyIdentifier(Base):
    """Official commercial register identifiers linked to a discovered company."""

    __tablename__ = "company_identifiers"
    __table_args__ = (
        UniqueConstraint(
            "country_code",
            "source_id",
            "identifier_type",
            "identifier_value",
            name="uq_company_identifiers_unique",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    identifier_type: Mapped[str] = mapped_column(String(64), nullable=False)
    identifier_value: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False)
    source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("registry_sources.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )

    company: Mapped["Company"] = relationship(back_populates="identifiers")


class CompanyRegistryRecord(Base):
    """Normalized provenance snapshot from a commercial register retrieval."""

    __tablename__ = "company_registry_records"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("registry_sources.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    source_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )
    source_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    normalized_data: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    source_payload_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False
    )

    company: Mapped["Company"] = relationship(back_populates="registry_records")


class DiscoveryJob(Base):
    """Tracks asynchronous or synchronous company discovery operations."""

    __tablename__ = "discovery_jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    registry_source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("registry_sources.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    search_query: Mapped[str] = mapped_column(String(300), nullable=False)
    country_code: Mapped[str] = mapped_column(String(2), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, default="PENDING", nullable=False)
    total_results: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    imported_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skipped_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True, nullable=False
    )

    source: Mapped["RegistrySource"] = relationship(lazy="selectin")
