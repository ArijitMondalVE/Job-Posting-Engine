"""Create company intelligence and commercial register tables.

Revision ID: 0003_company_intelligence
Revises: 0002_auth_rbac_audit
Create Date: 2026-12-01 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_company_intelligence"
down_revision: str | Sequence[str] | None = "0002_auth_rbac_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "registry_sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("source_type", sa.String(length=64), nullable=False),
        sa.Column("base_url", sa.String(length=500), nullable=False),
        sa.Column("documentation_url", sa.String(length=500), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("requires_api_key", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("rate_limit_configuration", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_registry_sources_code", "registry_sources", ["code"], unique=True)
    op.create_index(
        "ix_registry_sources_country_code", "registry_sources", ["country_code"], unique=False
    )

    op.create_table(
        "companies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("legal_name", sa.String(length=300), nullable=False),
        sa.Column("trading_name", sa.String(length=300), nullable=True),
        sa.Column("registration_number", sa.String(length=100), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("registered_address", sa.Text(), nullable=True),
        sa.Column("postal_code", sa.String(length=32), nullable=True),
        sa.Column("city", sa.String(length=120), nullable=True),
        sa.Column("region", sa.String(length=120), nullable=True),
        sa.Column("country", sa.String(length=120), nullable=True),
        sa.Column("company_status", sa.String(length=64), nullable=False),
        sa.Column("company_type", sa.String(length=120), nullable=True),
        sa.Column("incorporation_date", sa.Date(), nullable=True),
        sa.Column("dissolution_date", sa.Date(), nullable=True),
        sa.Column("industry_code", sa.String(length=64), nullable=True),
        sa.Column("industry_description", sa.String(length=300), nullable=True),
        sa.Column("website", sa.String(length=500), nullable=True),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("source_reference", sa.String(length=255), nullable=False),
        sa.Column("registry_last_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["registry_sources.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "country_code",
            "source_id",
            "registration_number",
            name="uq_companies_country_source_regnum",
        ),
    )
    op.create_index("ix_companies_legal_name", "companies", ["legal_name"], unique=False)
    op.create_index(
        "ix_companies_registration_number", "companies", ["registration_number"], unique=False
    )
    op.create_index("ix_companies_country_code", "companies", ["country_code"], unique=False)
    op.create_index("ix_companies_company_status", "companies", ["company_status"], unique=False)
    op.create_index("ix_companies_source_id", "companies", ["source_id"], unique=False)

    op.create_table(
        "company_identifiers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("identifier_type", sa.String(length=64), nullable=False),
        sa.Column("identifier_value", sa.String(length=128), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["registry_sources.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "country_code",
            "source_id",
            "identifier_type",
            "identifier_value",
            name="uq_company_identifiers_unique",
        ),
    )
    op.create_index(
        "ix_company_identifiers_company_id", "company_identifiers", ["company_id"], unique=False
    )
    op.create_index(
        "ix_company_identifiers_identifier_value",
        "company_identifiers",
        ["identifier_value"],
        unique=False,
    )

    op.create_table(
        "company_registry_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("source_reference", sa.String(length=255), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("normalized_data", sa.JSON(), nullable=False),
        sa.Column("source_payload_hash", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_id"], ["registry_sources.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_company_registry_records_company_id",
        "company_registry_records",
        ["company_id"],
        unique=False,
    )
    op.create_index(
        "ix_company_registry_records_source_id",
        "company_registry_records",
        ["source_id"],
        unique=False,
    )

    op.create_table(
        "discovery_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("registry_source_id", sa.Uuid(), nullable=False),
        sa.Column("search_query", sa.String(length=300), nullable=False),
        sa.Column("country_code", sa.String(length=2), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("total_results", sa.Integer(), nullable=False),
        sa.Column("imported_count", sa.Integer(), nullable=False),
        sa.Column("updated_count", sa.Integer(), nullable=False),
        sa.Column("skipped_count", sa.Integer(), nullable=False),
        sa.Column("failed_count", sa.Integer(), nullable=False),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["registry_source_id"], ["registry_sources.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_discovery_jobs_requested_by_user_id",
        "discovery_jobs",
        ["requested_by_user_id"],
        unique=False,
    )
    op.create_index(
        "ix_discovery_jobs_registry_source_id",
        "discovery_jobs",
        ["registry_source_id"],
        unique=False,
    )
    op.create_index(
        "ix_discovery_jobs_country_code", "discovery_jobs", ["country_code"], unique=False
    )
    op.create_index("ix_discovery_jobs_status", "discovery_jobs", ["status"], unique=False)
    op.create_index("ix_discovery_jobs_created_at", "discovery_jobs", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_table("discovery_jobs")
    op.drop_table("company_registry_records")
    op.drop_table("company_identifiers")
    op.drop_table("companies")
    op.drop_table("registry_sources")
