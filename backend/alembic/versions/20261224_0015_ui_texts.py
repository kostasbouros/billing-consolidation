"""ui texts

Texts of the screens in further languages, and corrections of the built-in Greek and English
(ADR 0008). The new permission comes from the seed, which Compose runs after every migration.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-24 00:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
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
        "ui_language",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        *_common(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ui_language")),
        sa.UniqueConstraint("code", name=op.f("uq_ui_language_code")),
        schema="core",
    )
    op.create_table(
        "ui_text",
        sa.Column("lang", sa.Text(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("question", sa.Text(), nullable=True),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("english", sa.Text(), nullable=False),
        *_common(),
        sa.CheckConstraint("source IN ('ai', 'person')", name=op.f("ck_ui_text_source")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ui_text")),
        sa.UniqueConstraint("lang", "key", name=op.f("uq_ui_text_lang_key")),
        schema="core",
    )


def downgrade() -> None:
    op.drop_table("ui_text", schema="core")
    op.drop_table("ui_language", schema="core")
