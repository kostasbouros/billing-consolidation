"""totp columns and recovery codes

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-21 23:10:25.015084
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "recovery_code",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("code_hash", sa.Text(), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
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
            ["user_id"],
            ["core.app_user.id"],
            name=op.f("fk_recovery_code_user_id_app_user"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recovery_code")),
        sa.UniqueConstraint("code_hash", name=op.f("uq_recovery_code_code_hash")),
        schema="core",
    )
    op.create_index(
        op.f("ix_recovery_code_user_id"), "recovery_code", ["user_id"], unique=False, schema="core"
    )
    op.add_column("app_user", sa.Column("totp_secret_enc", sa.Text(), nullable=True), schema="core")
    op.add_column(
        "app_user",
        sa.Column("totp_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        schema="core",
    )
    op.add_column(
        "app_user", sa.Column("totp_last_step", sa.BigInteger(), nullable=True), schema="core"
    )


def downgrade() -> None:
    op.drop_column("app_user", "totp_last_step", schema="core")
    op.drop_column("app_user", "totp_confirmed_at", schema="core")
    op.drop_column("app_user", "totp_secret_enc", schema="core")
    op.drop_index(op.f("ix_recovery_code_user_id"), table_name="recovery_code", schema="core")
    op.drop_table("recovery_code", schema="core")
