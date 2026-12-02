"""Create Phase 4 verification, representative, authorization, consent, document, and onboarding tables.

Revision ID: 0004_verification_consent_onboarding
Revises: 0003_company_intelligence
Create Date: 2026-12-01 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_verification_consent_onboarding"
down_revision: str | Sequence[str] | None = "0003_company_intelligence"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "companies",
        sa.Column(
            "lifecycle_status",
            sa.String(length=40),
            nullable=False,
            server_default="DISCOVERED",
        ),
    )
    op.add_column(
        "companies",
        sa.Column("lifecycle_status_updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "companies",
        sa.Column("lifecycle_status_reason", sa.Text(), nullable=True),
    )
    op.create_index("ix_companies_lifecycle_status", "companies", ["lifecycle_status"], unique=False)

    op.create_table(
        "company_verifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("verification_reference", sa.String(length=64), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("verification_type", sa.String(length=32), nullable=False),
        sa.Column("registry_source_id", sa.Uuid(), nullable=True),
        sa.Column("registration_number_checked", sa.String(length=100), nullable=True),
        sa.Column("legal_name_checked", sa.String(length=300), nullable=True),
        sa.Column("company_status_checked", sa.String(length=64), nullable=True),
        sa.Column("registered_address_checked", sa.Text(), nullable=True),
        sa.Column("registry_data_snapshot", sa.JSON(), nullable=False),
        sa.Column("registry_data_hash", sa.String(length=128), nullable=True),
        sa.Column("verification_method", sa.String(length=64), nullable=False),
        sa.Column("verification_notes", sa.Text(), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["registry_source_id"], ["registry_sources.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("verification_reference"),
    )
    op.create_index(
        "ix_company_verifications_company_id", "company_verifications", ["company_id"], unique=False
    )
    op.create_index(
        "ix_company_verifications_verification_status",
        "company_verifications",
        ["verification_status"],
        unique=False,
    )

    op.create_table(
        "company_representatives",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("business_email", sa.String(length=320), nullable=False),
        sa.Column("job_title", sa.String(length=150), nullable=False),
        sa.Column("phone_number", sa.String(length=50), nullable=True),
        sa.Column("representative_type", sa.String(length=40), nullable=False),
        sa.Column("identity_verification_status", sa.String(length=32), nullable=False),
        sa.Column("authority_verification_status", sa.String(length=32), nullable=False),
        sa.Column("verification_notes", sa.Text(), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_company_representatives_company_id",
        "company_representatives",
        ["company_id"],
        unique=False,
    )
    op.create_index(
        "ix_company_representatives_user_id", "company_representatives", ["user_id"], unique=False
    )
    op.create_index(
        "ix_company_representatives_authority_verification_status",
        "company_representatives",
        ["authority_verification_status"],
        unique=False,
    )

    op.create_table(
        "company_authorizations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("representative_id", sa.Uuid(), nullable=False),
        sa.Column("authorization_reference", sa.String(length=64), nullable=False),
        sa.Column("authorization_status", sa.String(length=32), nullable=False),
        sa.Column("authorization_version", sa.String(length=32), nullable=False),
        sa.Column("authorization_method", sa.String(length=64), nullable=False),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("authorized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by", sa.Uuid(), nullable=True),
        sa.Column("revocation_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["representative_id"], ["company_representatives.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["revoked_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("authorization_reference"),
    )
    op.create_index(
        "ix_company_authorizations_company_id",
        "company_authorizations",
        ["company_id"],
        unique=False,
    )
    op.create_index(
        "ix_company_authorizations_authorization_status",
        "company_authorizations",
        ["authorization_status"],
        unique=False,
    )

    op.create_table(
        "authorization_scopes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("authorization_id", sa.Uuid(), nullable=False),
        sa.Column("scope_code", sa.String(length=64), nullable=False),
        sa.Column("is_granted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["authorization_id"], ["company_authorizations.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_authorization_scopes_authorization_id",
        "authorization_scopes",
        ["authorization_id"],
        unique=False,
    )
    op.create_index(
        "ix_authorization_scopes_scope_code", "authorization_scopes", ["scope_code"], unique=False
    )

    op.create_table(
        "company_consents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("representative_id", sa.Uuid(), nullable=False),
        sa.Column("authorization_id", sa.Uuid(), nullable=False),
        sa.Column("consent_type", sa.String(length=64), nullable=False),
        sa.Column("consent_version", sa.String(length=32), nullable=False),
        sa.Column("consent_status", sa.String(length=32), nullable=False),
        sa.Column("consent_text_snapshot", sa.Text(), nullable=False),
        sa.Column("consent_document_id", sa.Uuid(), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("withdrawal_reason", sa.Text(), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=512), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["authorization_id"], ["company_authorizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["representative_id"], ["company_representatives.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_company_consents_company_id", "company_consents", ["company_id"], unique=False
    )
    op.create_index(
        "ix_company_consents_authorization_id",
        "company_consents",
        ["authorization_id"],
        unique=False,
    )
    op.create_index(
        "ix_company_consents_consent_status", "company_consents", ["consent_status"], unique=False
    )

    op.create_table(
        "company_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=True),
        sa.Column("document_type", sa.String(length=64), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("mime_type", sa.String(length=120), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("checksum_sha256", sa.String(length=128), nullable=False),
        sa.Column("document_status", sa.String(length=32), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key"),
    )
    op.create_index(
        "ix_company_documents_company_id", "company_documents", ["company_id"], unique=False
    )
    op.create_index(
        "ix_company_documents_document_status",
        "company_documents",
        ["document_status"],
        unique=False,
    )

    op.create_table(
        "company_onboardings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("onboarding_reference", sa.String(length=64), nullable=False),
        sa.Column("onboarding_status", sa.String(length=32), nullable=False),
        sa.Column("assigned_to", sa.Uuid(), nullable=True),
        sa.Column("checklist_json", sa.JSON(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completion_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assigned_to"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id"),
        sa.UniqueConstraint("onboarding_reference"),
    )
    op.create_index(
        "ix_company_onboardings_onboarding_status",
        "company_onboardings",
        ["onboarding_status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("company_onboardings")
    op.drop_table("company_documents")
    op.drop_table("company_consents")
    op.drop_table("authorization_scopes")
    op.drop_table("company_authorizations")
    op.drop_table("company_representatives")
    op.drop_table("company_verifications")
    op.drop_index("ix_companies_lifecycle_status", table_name="companies")
    op.drop_column("companies", "lifecycle_status_reason")
    op.drop_column("companies", "lifecycle_status_updated_at")
    op.drop_column("companies", "lifecycle_status")
