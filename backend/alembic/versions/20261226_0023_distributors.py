"""distributors of 3DTracking files (ADR 0017)

Only adds a table and columns that may be empty, so the version before this one keeps working and
runs already stored have no distributor. The app's role gets its rights on the new table from the
default privileges of 0009.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-26 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

HOLDERS = (
    ("staging", "import_batch"),
    ("recon", "device_result"),
    ("recon", "active_unit_finding"),
)


def upgrade() -> None:
    now = sa.text("now()")
    op.create_table(
        "distributor",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("name_key", sa.Text(), nullable=False),
        sa.Column("removed_at", sa.DateTime(timezone=True)),
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_distributor")),
        sa.UniqueConstraint("name_key", name=op.f("uq_distributor_name_key")),
        schema="core",
    )
    for schema, table in HOLDERS:
        op.add_column(table, sa.Column("distributor_id", sa.BigInteger()), schema=schema)
        op.create_foreign_key(
            op.f(f"fk_{table}_distributor_id_distributor"),
            table,
            "distributor",
            ["distributor_id"],
            ["id"],
            source_schema=schema,
            referent_schema="core",
        )


def downgrade() -> None:
    for schema, table in HOLDERS:
        op.drop_column(table, "distributor_id", schema=schema)
    op.drop_table("distributor", schema="core")
