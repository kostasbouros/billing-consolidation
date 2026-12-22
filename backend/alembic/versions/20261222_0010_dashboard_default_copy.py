"""dashboard default copy

A user's own saved version of the system default dashboard (phase-6 spec): saving the default
as a non-Administrator creates it, "reset" deletes it. At most one per user.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-22 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "dashboard",
        sa.Column("is_default_copy", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        schema="core",
    )
    op.create_index(
        "uq_dashboard_one_default_copy_per_owner",
        "dashboard",
        ["owner_id"],
        unique=True,
        schema="core",
        postgresql_where=sa.text("is_default_copy"),
    )


def downgrade() -> None:
    op.drop_index("uq_dashboard_one_default_copy_per_owner", table_name="dashboard", schema="core")
    op.drop_column("dashboard", "is_default_copy", schema="core")
