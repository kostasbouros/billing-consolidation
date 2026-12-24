"""team dashboards

A ready-made dashboard has no owner and names its team. The four rows, the Operations role and its
permission come from the seed (python -m app.db.seed), which Compose runs after every migration.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-23 23:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("dashboard", sa.Column("team", sa.Text(), nullable=True), schema="core")
    op.create_unique_constraint(op.f("uq_dashboard_team"), "dashboard", ["team"], schema="core")


def downgrade() -> None:
    op.execute("DELETE FROM core.dashboard WHERE team IS NOT NULL")
    op.drop_constraint(op.f("uq_dashboard_team"), "dashboard", schema="core", type_="unique")
    op.drop_column("dashboard", "team", schema="core")
