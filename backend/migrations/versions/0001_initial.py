"""Initial empty baseline migration.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-01 00:00:00.000000
"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "0001_initial"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Establish baseline Alembic revision."""


def downgrade() -> None:
    """Revert baseline Alembic revision."""
