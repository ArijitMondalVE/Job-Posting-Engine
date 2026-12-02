import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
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


class JobModificationProposal(Base):
    """AI-assisted job modification or remote/hybrid conversion proposal."""

    __tablename__ = "job_modification_proposals"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_job_mod_prop_idempotency"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("jobs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("job_generation_versions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    accepted_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("job_generation_versions.id", ondelete="SET NULL"), nullable=True
    )
    proposal_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), index=True, default="GENERATED", nullable=False
    )
    original_work_arrangement: Mapped[str] = mapped_column(String(40), nullable=False)
    proposed_work_arrangement: Mapped[str] = mapped_column(String(40), nullable=False)
    requested_changes: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    proposed_changes: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    provenance_data: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    validation_result: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    quality_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ai_provider: Mapped[str] = mapped_column(String(64), nullable=False)
    ai_model: Mapped[str] = mapped_column(String(120), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    actions: Mapped[list["JobModificationAction"]] = relationship(
        back_populates="proposal", cascade="all, delete-orphan"
    )


class RemoteEligibilityEvaluation(Base):
    """Deterministic evidence-based remote/hybrid conversion eligibility evaluation."""

    __tablename__ = "remote_eligibility_evaluations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("jobs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("job_generation_versions.id", ondelete="CASCADE"), nullable=False
    )
    target_work_arrangement: Mapped[str] = mapped_column(String(40), nullable=False)
    result: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    criteria_results: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    evidence_references: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    missing_information: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    blocking_reasons: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    evaluator_version: Mapped[str] = mapped_column(String(32), default="2026-12.v1", nullable=False)
    evaluated_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True, nullable=False
    )


class JobModificationAction(Base):
    """Append-only history of actions taken on a modification proposal."""

    __tablename__ = "job_modification_actions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    proposal_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("job_modification_proposals.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action_type: Mapped[str] = mapped_column(String(40), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    action_metadata: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True, nullable=False
    )

    proposal: Mapped["JobModificationProposal"] = relationship(back_populates="actions")


class JobVersionComparison(Base):
    """Persisted deterministic comparison between two immutable job versions."""

    __tablename__ = "job_version_comparisons"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("jobs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("job_generation_versions.id", ondelete="CASCADE"), nullable=False
    )
    target_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("job_generation_versions.id", ondelete="CASCADE"), nullable=False
    )
    comparison_data: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    material_change_summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True, nullable=False
    )
