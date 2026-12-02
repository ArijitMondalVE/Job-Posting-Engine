"""Create Phase 8 job approval and controlled publishing tables."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008_job_approval_publishing"
down_revision: str | None = "0007_ai_job_generation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "job_approvals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("job_version_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("submitted_by", sa.Uuid(), nullable=False),
        sa.Column("assigned_reviewer_id", sa.Uuid(), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("approval_status", sa.String(length=32), nullable=False),
        sa.Column("submission_note", sa.Text(), nullable=True),
        sa.Column("reviewer_comment", sa.Text(), nullable=True),
        sa.Column("quality_score_snapshot", sa.Integer(), nullable=False),
        sa.Column("validation_snapshot", sa.JSON(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assigned_reviewer_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_version_id"], ["job_generation_versions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_job_approvals_approval_status"), "job_approvals", ["approval_status"])
    op.create_index(op.f("ix_job_approvals_assigned_reviewer_id"), "job_approvals", ["assigned_reviewer_id"])
    op.create_index(op.f("ix_job_approvals_company_id"), "job_approvals", ["company_id"])
    op.create_index(op.f("ix_job_approvals_job_id"), "job_approvals", ["job_id"])
    op.create_index(op.f("ix_job_approvals_job_version_id"), "job_approvals", ["job_version_id"])

    op.create_table(
        "job_approval_actions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("approval_id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("job_version_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("previous_status", sa.String(length=32), nullable=True),
        sa.Column("new_status", sa.String(length=32), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("action_metadata", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["approval_id"], ["job_approvals.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_version_id"], ["job_generation_versions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_job_approval_actions_approval_id"), "job_approval_actions", ["approval_id"])
    op.create_index(op.f("ix_job_approval_actions_created_at"), "job_approval_actions", ["created_at"])
    op.create_index(op.f("ix_job_approval_actions_job_id"), "job_approval_actions", ["job_id"])

    op.create_table(
        "job_publishing_eligibility_evaluations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("job_version_id", sa.Uuid(), nullable=False),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("checks", sa.JSON(), nullable=False),
        sa.Column("failure_reasons", sa.JSON(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("remediation_actions", sa.JSON(), nullable=False),
        sa.Column("evaluated_by", sa.Uuid(), nullable=True),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["evaluated_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_version_id"], ["job_generation_versions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_job_publishing_eligibility_evaluations_company_id"), "job_publishing_eligibility_evaluations", ["company_id"])
    op.create_index(op.f("ix_job_publishing_eligibility_evaluations_evaluated_at"), "job_publishing_eligibility_evaluations", ["evaluated_at"])
    op.create_index(op.f("ix_job_publishing_eligibility_evaluations_job_id"), "job_publishing_eligibility_evaluations", ["job_id"])
    op.create_index(op.f("ix_job_publishing_eligibility_evaluations_outcome"), "job_publishing_eligibility_evaluations", ["outcome"])

    op.create_table(
        "job_publishing_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("job_version_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("approval_id", sa.Uuid(), nullable=True),
        sa.Column("requested_by", sa.Uuid(), nullable=True),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("environment", sa.String(length=32), nullable=False),
        sa.Column("operation", sa.String(length=32), nullable=False),
        sa.Column("request_status", sa.String(length=40), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("provider_reference", sa.String(length=255), nullable=True),
        sa.Column("sourced_posting_id", sa.String(length=128), nullable=True),
        sa.Column("mapping_version", sa.String(length=32), nullable=False),
        sa.Column("confirmed_by_user", sa.Boolean(), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message_safe", sa.Text(), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["approval_id"], ["job_approvals.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_version_id"], ["job_generation_versions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_job_pub_req_idempotency"),
    )
    op.create_index(op.f("ix_job_publishing_requests_company_id"), "job_publishing_requests", ["company_id"])
    op.create_index(op.f("ix_job_publishing_requests_job_id"), "job_publishing_requests", ["job_id"])
    op.create_index(op.f("ix_job_publishing_requests_job_version_id"), "job_publishing_requests", ["job_version_id"])
    op.create_index(op.f("ix_job_publishing_requests_request_status"), "job_publishing_requests", ["request_status"])
    op.create_index(op.f("ix_job_publishing_requests_requested_at"), "job_publishing_requests", ["requested_at"])

    op.create_table(
        "job_publishing_attempts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("publishing_request_id", sa.Uuid(), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("environment", sa.String(length=32), nullable=False),
        sa.Column("request_reference", sa.String(length=128), nullable=False),
        sa.Column("response_reference", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_category", sa.String(length=64), nullable=True),
        sa.Column("safe_error_details", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["publishing_request_id"], ["job_publishing_requests.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_job_publishing_attempts_publishing_request_id"), "job_publishing_attempts", ["publishing_request_id"])
    op.create_index(op.f("ix_job_publishing_attempts_status"), "job_publishing_attempts", ["status"])

    op.create_table(
        "job_publishing_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("publishing_request_id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("event_status", sa.String(length=32), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["publishing_request_id"], ["job_publishing_requests.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_job_publishing_events_company_id"), "job_publishing_events", ["company_id"])
    op.create_index(op.f("ix_job_publishing_events_created_at"), "job_publishing_events", ["created_at"])
    op.create_index(op.f("ix_job_publishing_events_event_type"), "job_publishing_events", ["event_type"])
    op.create_index(op.f("ix_job_publishing_events_job_id"), "job_publishing_events", ["job_id"])
    op.create_index(op.f("ix_job_publishing_events_publishing_request_id"), "job_publishing_events", ["publishing_request_id"])


def downgrade() -> None:
    op.drop_table("job_publishing_events")
    op.drop_table("job_publishing_attempts")
    op.drop_table("job_publishing_requests")
    op.drop_table("job_publishing_eligibility_evaluations")
    op.drop_table("job_approval_actions")
    op.drop_table("job_approvals")
