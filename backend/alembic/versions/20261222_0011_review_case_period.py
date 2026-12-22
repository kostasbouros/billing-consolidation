"""review case period

The months a review case's subject was seen in (phase-7 spec): publishing a run links each
unexplained device to its live case, one row per case and month.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-22 21:57:37.667306
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "review_case_period",
        sa.Column("case_id", sa.BigInteger(), nullable=False),
        sa.Column("period", sa.Date(), nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["core.review_case.id"],
            name=op.f("fk_review_case_period_case_id_review_case"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["period"], ["core.period.period"], name=op.f("fk_review_case_period_period_period")
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["recon.recon_run.id"],
            name=op.f("fk_review_case_period_run_id_recon_run"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_review_case_period")),
        sa.UniqueConstraint("case_id", "period", name=op.f("uq_review_case_period_case_id_period")),
        schema="core",
    )
    op.create_index(
        op.f("ix_review_case_period_case_id"),
        "review_case_period",
        ["case_id"],
        unique=False,
        schema="core",
    )
    op.create_index(
        op.f("ix_review_case_period_period"),
        "review_case_period",
        ["period"],
        unique=False,
        schema="core",
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_review_case_period_period"), table_name="review_case_period", schema="core"
    )
    op.drop_index(
        op.f("ix_review_case_period_case_id"), table_name="review_case_period", schema="core"
    )
    op.drop_table("review_case_period", schema="core")
