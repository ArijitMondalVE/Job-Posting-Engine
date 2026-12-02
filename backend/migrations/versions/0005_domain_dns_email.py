"""Create Phase 5 domain, ownership verification, provider connection, DNS, and email tables.

Revision ID: 0005_domain_dns_email
Revises: 0004_verification_consent_onboarding
Create Date: 2026-12-01 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_domain_dns_email"
down_revision: str | Sequence[str] | None = "0004_verification_consent_onboarding"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "domains",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("domain_name", sa.String(length=255), nullable=False),
        sa.Column("normalized_domain_name", sa.String(length=255), nullable=False),
        sa.Column("registrar_name", sa.String(length=100), nullable=True),
        sa.Column("registrar_domain_reference", sa.String(length=255), nullable=True),
        sa.Column("dns_provider", sa.String(length=100), nullable=True),
        sa.Column("dns_zone_reference", sa.String(length=255), nullable=True),
        sa.Column("domain_status", sa.String(length=48), nullable=False),
        sa.Column("ownership_verification_status", sa.String(length=32), nullable=False),
        sa.Column("management_status", sa.String(length=32), nullable=False),
        sa.Column("registered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_registry_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_dns_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("normalized_domain_name"),
    )
    op.create_index("ix_domains_company_id", "domains", ["company_id"], unique=False)
    op.create_index(
        "ix_domains_normalized_domain_name", "domains", ["normalized_domain_name"], unique=True
    )
    op.create_index("ix_domains_domain_status", "domains", ["domain_status"], unique=False)
    op.create_index(
        "ix_domains_ownership_verification_status",
        "domains",
        ["ownership_verification_status"],
        unique=False,
    )

    op.create_table(
        "domain_ownership_verifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("domain_id", sa.Uuid(), nullable=False),
        sa.Column("verification_method", sa.String(length=32), nullable=False),
        sa.Column("challenge_token_hash", sa.String(length=128), nullable=False),
        sa.Column("challenge_value", sa.String(length=255), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["domain_id"], ["domains.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("challenge_token_hash"),
    )
    op.create_index(
        "ix_domain_ownership_verifications_domain_id",
        "domain_ownership_verifications",
        ["domain_id"],
        unique=False,
    )
    op.create_index(
        "ix_domain_ownership_verifications_verification_status",
        "domain_ownership_verifications",
        ["verification_status"],
        unique=False,
    )

    op.create_table(
        "domain_provider_connections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("domain_id", sa.Uuid(), nullable=False),
        sa.Column("provider_type", sa.String(length=32), nullable=False),
        sa.Column("provider_name", sa.String(length=100), nullable=False),
        sa.Column("external_account_reference", sa.String(length=255), nullable=True),
        sa.Column("connection_status", sa.String(length=32), nullable=False),
        sa.Column("credential_reference", sa.String(length=255), nullable=False),
        sa.Column("granted_permissions", sa.JSON(), nullable=False),
        sa.Column("connected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("disconnected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["domain_id"], ["domains.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_domain_provider_connections_company_id",
        "domain_provider_connections",
        ["company_id"],
        unique=False,
    )
    op.create_index(
        "ix_domain_provider_connections_domain_id",
        "domain_provider_connections",
        ["domain_id"],
        unique=False,
    )
    op.create_index(
        "ix_domain_provider_connections_connection_status",
        "domain_provider_connections",
        ["connection_status"],
        unique=False,
    )

    op.create_table(
        "dns_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("domain_id", sa.Uuid(), nullable=False),
        sa.Column("provider_record_id", sa.String(length=255), nullable=True),
        sa.Column("record_type", sa.String(length=16), nullable=False),
        sa.Column("record_name", sa.String(length=255), nullable=False),
        sa.Column("record_value", sa.Text(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=True),
        sa.Column("ttl", sa.Integer(), nullable=False),
        sa.Column("proxied", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("managed_by_platform", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("record_status", sa.String(length=32), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["domain_id"], ["domains.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "domain_id",
            "record_type",
            "record_name",
            "record_value",
            name="uq_dns_records_domain_type_name_val",
        ),
    )
    op.create_index("ix_dns_records_domain_id", "dns_records", ["domain_id"], unique=False)
    op.create_index("ix_dns_records_record_type", "dns_records", ["record_type"], unique=False)

    op.create_table(
        "dns_change_plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("domain_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("plan_reference", sa.String(length=64), nullable=False),
        sa.Column("purpose", sa.String(length=255), nullable=False),
        sa.Column("change_status", sa.String(length=32), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rollback_plan", sa.JSON(), nullable=False),
        sa.Column("failure_summary", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["domain_id"], ["domains.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
        sa.UniqueConstraint("plan_reference"),
    )
    op.create_index("ix_dns_change_plans_domain_id", "dns_change_plans", ["domain_id"], unique=False)
    op.create_index(
        "ix_dns_change_plans_company_id", "dns_change_plans", ["company_id"], unique=False
    )
    op.create_index(
        "ix_dns_change_plans_change_status", "dns_change_plans", ["change_status"], unique=False
    )

    op.create_table(
        "dns_change_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("change_plan_id", sa.Uuid(), nullable=False),
        sa.Column("operation", sa.String(length=16), nullable=False),
        sa.Column("record_type", sa.String(length=16), nullable=False),
        sa.Column("record_name", sa.String(length=255), nullable=False),
        sa.Column("previous_value", sa.Text(), nullable=True),
        sa.Column("proposed_value", sa.Text(), nullable=True),
        sa.Column("previous_ttl", sa.Integer(), nullable=True),
        sa.Column("proposed_ttl", sa.Integer(), nullable=True),
        sa.Column("previous_priority", sa.Integer(), nullable=True),
        sa.Column("proposed_priority", sa.Integer(), nullable=True),
        sa.Column("item_status", sa.String(length=32), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["change_plan_id"], ["dns_change_plans.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_dns_change_items_change_plan_id", "dns_change_items", ["change_plan_id"], unique=False
    )

    op.create_table(
        "email_domain_configurations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("domain_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("email_provider", sa.String(length=100), nullable=False),
        sa.Column("configuration_status", sa.String(length=32), nullable=False),
        sa.Column("provider_domain_reference", sa.String(length=255), nullable=True),
        sa.Column("mx_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("spf_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("dkim_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("dmarc_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["domain_id"], ["domains.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_email_domain_configurations_domain_id",
        "email_domain_configurations",
        ["domain_id"],
        unique=False,
    )
    op.create_index(
        "ix_email_domain_configurations_company_id",
        "email_domain_configurations",
        ["company_id"],
        unique=False,
    )
    op.create_index(
        "ix_email_domain_configurations_configuration_status",
        "email_domain_configurations",
        ["configuration_status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("email_domain_configurations")
    op.drop_table("dns_change_items")
    op.drop_table("dns_change_plans")
    op.drop_table("dns_records")
    op.drop_table("domain_provider_connections")
    op.drop_table("domain_ownership_verifications")
    op.drop_table("domains")
