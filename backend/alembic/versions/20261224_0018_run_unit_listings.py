"""a run may read several unit listings

unit_batch_ids holds them all; unit_batch_id stays as the newest, so the version before this one
keeps working. Existing runs read one.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-24 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "recon_run",
        sa.Column(
            "unit_batch_ids",
            postgresql.ARRAY(sa.BigInteger()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        schema="recon",
    )
    op.execute(
        "UPDATE recon.recon_run SET unit_batch_ids = ARRAY[unit_batch_id] "
        "WHERE unit_batch_id IS NOT NULL"
    )


def downgrade() -> None:
    op.drop_column("recon_run", "unit_batch_ids", schema="recon")
