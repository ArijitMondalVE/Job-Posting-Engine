"""Create Phase 6 Indeed ATS partner, mapping, eligibility, readiness, and sync tables.

Revision ID: 0006_indeed_partner_foundation
Revises: 0005_domain_dns_email
Create Date: 2026-12-01 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_indeed_partner_foundation"
down_revision: str | Sequence[str] | None = "0005_domain_dns_email"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "indeed_partner_configs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("integration_name", sa.String(length=120), nullable=False),
        sa.Column("environment", sa.String(length=32), nullable=False),
        sa.Column("partner_status", sa.String(length=32), nullable=False),
        sa.Column("application_status", sa.String(length=32), nullable=False),
        sa.Column("developer_agreement_status", sa.String(length=32), nullable=False),
        sa.Column("job_sync_service_status", sa.String(length=32), nullable=False),
        sa.Column("indeed_apply_status", sa.String(length=32), nullable=False),
        sa.Column("partner_account_reference", sa.String(length=255), nullable=True),
        sa.Column("client_id_secret_reference", sa.String(length=255), nullable=True),
        sa.Column("client_secret_reference", sa.String(length=255), nullable=True),
        sa.Column("api_base_url", sa.String(length=500), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "production_publishing_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("last_health_check_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("integration_name"),
    )

    op.create_table(
        "indeed_employer_mappings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("internal_employer_reference", sa.String(length=128), nullable=False),
        sa.Column("indeed_employer_id", sa.String(length=128), nullable=False),
        sa.Column("employer_display_name", sa.String(length=300), nullable=False),
        sa.Column("employer_type", sa.String(length=40), nullable=False),
        sa.Column("mapping_status", sa.String(length=32), nullable=False),
        sa.Column("mapping_source", sa.String(length=64), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("indeed_employer_id", name="uq_indeed_employer_id"),
    )
    op.create_index(
        "ix_indeed_employer_mappings_company_id",
        "indeed_employer_mappings",
        ["company_id"],
        unique=False,
    )
    op.create_index(
        "ix_indeed_employer_mappings_indeed_employer_id",
        "indeed_employer_mappings",
        ["indeed_employer_id"],
        unique=False,
    )
    op.create_index(
        "ix_indeed_employer_mappings_mapping_status",
        "indeed_employer_mappings",
        ["mapping_status"],
        unique=False,
    )

    op.create_table(
        "indeed_commercial_subscriptions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("subscription_status", sa.String(length=32), nullable=False),
        sa.Column("source_system", sa.String(length=64), nullable=False),
        sa.Column("source_reference", sa.String(length=255), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id"),
    )
    op.create_index(
        "ix_indeed_commercial_subscriptions_subscription_status",
        "indeed_commercial_subscriptions",
        ["subscription_status"],
        unique=False,
    )

    op.create_table(
        "indeed_eligibility_evaluations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("policy_version", sa.String(length=32), nullable=False),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("failed_checks", sa.JSON(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("missing_requirements", sa.JSON(), nullable=False),
        sa.Column("evaluated_by", sa.Uuid(), nullable=True),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["evaluated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_indeed_eligibility_evaluations_company_id",
        "indeed_eligibility_evaluations",
        ["company_id"],
        unique=False,
    )
    op.create_index(
        "ix_indeed_eligibility_evaluations_outcome",
        "indeed_eligibility_evaluations",
        ["outcome"],
        unique=False,
    )

    op.create_table(
        "indeed_career_site_readiness",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("domain_id", sa.Uuid(), nullable=True),
        sa.Column("career_site_url", sa.String(length=500), nullable=True),
        sa.Column("career_site_status", sa.String(length=32), nullable=False),
        sa.Column(
            "ownership_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column(
            "publicly_accessible", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column(
            "is_job_source_of_truth",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_validated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("validation_errors", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["domain_id"], ["domains.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id"),
    )

    op.create_table(
        "indeed_client_integrations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("integration_status", sa.String(length=32), nullable=False),
        sa.Column("opt_out_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("opt_out_reason", sa.Text(), nullable=True),
        sa.Column("disabled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id"),
    )
    op.create_index(
        "ix_indeed_client_integrations_integration_status",
        "indeed_client_integrations",
        ["integration_status"],
        unique=False,
    )

    op.create_table(
        "indeed_job_mappings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("internal_job_id", sa.Uuid(), nullable=True),
        sa.Column("indeed_employer_id", sa.String(length=128), nullable=True),
        sa.Column("indeed_job_posting_id", sa.String(length=128), nullable=True),
        sa.Column("sourced_posting_id", sa.String(length=128), nullable=False),
        sa.Column("job_sync_status", sa.String(length=32), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
        sa.Column("last_error_summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "sourced_posting_id", name="uq_indeed_company_sourced_id"),
    )
    op.create_index(
        "ix_indeed_job_mappings_company_id", "indeed_job_mappings", ["company_id"], unique=False
    )
    op.create_index(
        "ix_indeed_job_mappings_internal_job_id",
        "indeed_job_mappings",
        ["internal_job_id"],
        unique=False,
    )
    op.create_index(
        "ix_indeed_job_mappings_job_sync_status",
        "indeed_job_mappings",
        ["job_sync_status"],
        unique=False,
    )

    op.create_table(
        "indeed_sync_checkpoints",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("integration_id", sa.Uuid(), nullable=False),
        sa.Column("checkpoint_type", sa.String(length=64), nullable=False),
        sa.Column("last_successful_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("cursor_or_reference", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["integration_id"], ["indeed_client_integrations.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_indeed_sync_checkpoints_company_id",
        "indeed_sync_checkpoints",
        ["company_id"],
        unique=False,
    )

    op.create_table(
        "indeed_sync_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("internal_job_id", sa.Uuid(), nullable=True),
        sa.Column("indeed_job_mapping_id", sa.Uuid(), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("event_status", sa.String(length=32), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("request_reference", sa.String(length=128), nullable=True),
        sa.Column("response_reference", sa.String(length=128), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["indeed_job_mapping_id"], ["indeed_job_mappings.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index(
        "ix_indeed_sync_events_company_id", "indeed_sync_events", ["company_id"], unique=False
    )
    op.create_index(
        "ix_indeed_sync_events_event_status", "indeed_sync_events", ["event_status"], unique=False
    )


def downgrade() -> None:
    op.drop_table("indeed_sync_events")
    op.drop_table("indeed_sync_checkpoints")
    op.drop_table("indeed_job_mappings")
    op.drop_table("indeed_client_integrations")
    op.drop_table("indeed_career_site_readiness")
    op.drop_table("indeed_eligibility_evaluations")
    op.drop_table("indeed_commercial_subscriptions")
    op.drop_table("indeed_employer_mappings")
    op.drop_table("indeed_partner_configs")
