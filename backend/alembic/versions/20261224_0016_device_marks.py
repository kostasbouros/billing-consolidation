"""device marks

A product and a status that people give to devices by hand, many at once. Labels only: no result
of a run reads them. Rows are appended; a device's newest one counts, so deleting a batch undoes it.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-24 05:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _common() -> list[sa.Column]:  # type: ignore[type-arg]
    now = sa.text("now()")
    return [
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "device_mark_batch",
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        *_common(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_device_mark_batch")),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["core.app_user.id"],
            name=op.f("fk_device_mark_batch_created_by_app_user"),
        ),
        schema="core",
    )
    op.create_table(
        "device_mark",
        sa.Column("batch_id", sa.BigInteger(), nullable=False),
        sa.Column("device_key", sa.Text(), nullable=False),
        sa.Column("product", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("case_id", sa.BigInteger(), nullable=True),
        sa.Column("case_was", sa.Text(), nullable=True),
        *_common(),
        sa.CheckConstraint(
            "status IN ('billed_in_ax', 'not_billable', 'terminated', 'duplicate', 'other')",
            name=op.f("ck_device_mark_status"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_device_mark")),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["core.device_mark_batch.id"],
            name=op.f("fk_device_mark_batch_id_device_mark_batch"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["core.review_case.id"],
            name=op.f("fk_device_mark_case_id_review_case"),
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint(
            "batch_id", "device_key", name=op.f("uq_device_mark_batch_id_device_key")
        ),
        schema="core",
    )
    for column in ("device_key", "case_id"):
        op.create_index(
            op.f(f"ix_device_mark_{column}"), "device_mark", [column], unique=False, schema="core"
        )


def downgrade() -> None:
    op.drop_table("device_mark", schema="core")
    op.drop_table("device_mark_batch", schema="core")
