"""Create Phase 9 AI job modification, remote eligibility, and comparison tables."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0009_ai_job_modification"
down_revision: str | None = "0008_job_approval_publishing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "job_modification_proposals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("source_version_id", sa.Uuid(), nullable=False),
        sa.Column("accepted_version_id", sa.Uuid(), nullable=True),
        sa.Column("proposal_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("original_work_arrangement", sa.String(length=40), nullable=False),
        sa.Column("proposed_work_arrangement", sa.String(length=40), nullable=False),
        sa.Column("requested_changes", sa.JSON(), nullable=False),
        sa.Column("proposed_changes", sa.JSON(), nullable=False),
        sa.Column("provenance_data", sa.JSON(), nullable=False),
        sa.Column("validation_result", sa.JSON(), nullable=False),
        sa.Column("quality_score", sa.Integer(), nullable=False),
        sa.Column("ai_provider", sa.String(length=64), nullable=False),
        sa.Column("ai_model", sa.String(length=120), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["accepted_version_id"], ["job_generation_versions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_version_id"], ["job_generation_versions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_job_mod_prop_idempotency"),
    )
    op.create_index(op.f("ix_job_modification_proposals_company_id"), "job_modification_proposals", ["company_id"])
    op.create_index(op.f("ix_job_modification_proposals_created_at"), "job_modification_proposals", ["created_at"])
    op.create_index(op.f("ix_job_modification_proposals_job_id"), "job_modification_proposals", ["job_id"])
    op.create_index(op.f("ix_job_modification_proposals_proposal_type"), "job_modification_proposals", ["proposal_type"])
    op.create_index(op.f("ix_job_modification_proposals_source_version_id"), "job_modification_proposals", ["source_version_id"])
    op.create_index(op.f("ix_job_modification_proposals_status"), "job_modification_proposals", ["status"])

    op.create_table(
        "remote_eligibility_evaluations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("source_version_id", sa.Uuid(), nullable=False),
        sa.Column("target_work_arrangement", sa.String(length=40), nullable=False),
        sa.Column("result", sa.String(length=32), nullable=False),
        sa.Column("criteria_results", sa.JSON(), nullable=False),
        sa.Column("evidence_references", sa.JSON(), nullable=False),
        sa.Column("missing_information", sa.JSON(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("blocking_reasons", sa.JSON(), nullable=False),
        sa.Column("evaluator_version", sa.String(length=32), nullable=False),
        sa.Column("evaluated_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["evaluated_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_version_id"], ["job_generation_versions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_remote_eligibility_evaluations_company_id"), "remote_eligibility_evaluations", ["company_id"])
    op.create_index(op.f("ix_remote_eligibility_evaluations_created_at"), "remote_eligibility_evaluations", ["created_at"])
    op.create_index(op.f("ix_remote_eligibility_evaluations_job_id"), "remote_eligibility_evaluations", ["job_id"])
    op.create_index(op.f("ix_remote_eligibility_evaluations_result"), "remote_eligibility_evaluations", ["result"])

    op.create_table(
        "job_modification_actions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("proposal_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("action_type", sa.String(length=40), nullable=False),
        sa.Column("previous_status", sa.String(length=32), nullable=True),
        sa.Column("new_status", sa.String(length=32), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("action_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["proposal_id"], ["job_modification_proposals.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_job_modification_actions_created_at"), "job_modification_actions", ["created_at"])
    op.create_index(op.f("ix_job_modification_actions_proposal_id"), "job_modification_actions", ["proposal_id"])

    op.create_table(
        "job_version_comparisons",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("source_version_id", sa.Uuid(), nullable=False),
        sa.Column("target_version_id", sa.Uuid(), nullable=False),
        sa.Column("comparison_data", sa.JSON(), nullable=False),
        sa.Column("material_change_summary", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_version_id"], ["job_generation_versions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_version_id"], ["job_generation_versions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_job_version_comparisons_created_at"), "job_version_comparisons", ["created_at"])
    op.create_index(op.f("ix_job_version_comparisons_job_id"), "job_version_comparisons", ["job_id"])


def downgrade() -> None:
    op.drop_table("job_version_comparisons")
    op.drop_table("job_modification_actions")
    op.drop_table("remote_eligibility_evaluations")
    op.drop_table("job_modification_proposals")
