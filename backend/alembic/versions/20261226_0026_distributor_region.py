"""region of a distributor (ADR 0018)

Only adds a column that may be empty, so the version before this one keeps working.

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-26 18:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("distributor", sa.Column("region", sa.Text()), schema="core")


def downgrade() -> None:
    op.drop_column("distributor", "region", schema="core")
