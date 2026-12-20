"""core reference tables

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-20 22:02:12.398033
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "customer",
        sa.Column("ax_billing_code", sa.Text(), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("segment", sa.Text(), nullable=True),
        sa.Column("is_internal", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer")),
        sa.UniqueConstraint("ax_billing_code", name=op.f("uq_customer_ax_billing_code")),
        schema="core",
    )
    op.create_table(
        "import_profile",
        sa.Column("source_type", sa.Text(), nullable=False),
        sa.Column("definition", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("schema_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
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
        sa.CheckConstraint(
            "source_type IN ('invoice_3dt', 'ax', 'unit_listing')",
            name=op.f("ck_import_profile_source_type"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_profile")),
        sa.UniqueConstraint("source_type", name=op.f("uq_import_profile_source_type")),
        schema="core",
    )
    op.create_table(
        "invoice_region",
        sa.Column("invoice_no", sa.Text(), nullable=False),
        sa.Column("region", sa.Text(), nullable=False),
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
        sa.CheckConstraint(
            "region IN ('greece', 'international')", name=op.f("ck_invoice_region_region")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invoice_region")),
        sa.UniqueConstraint("invoice_no", name=op.f("uq_invoice_region_invoice_no")),
        schema="core",
    )
    op.create_table(
        "login_attempt",
        sa.Column("email_hash", sa.Text(), nullable=False),
        sa.Column("ip", postgresql.INET(), nullable=True),
        sa.Column(
            "at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("succeeded", sa.Boolean(), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_login_attempt")),
        schema="core",
    )
    op.create_index(
        "ix_login_attempt_email_hash_at",
        "login_attempt",
        ["email_hash", "at"],
        unique=False,
        schema="core",
    )
    op.create_table(
        "setting",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_setting")),
        sa.UniqueConstraint("key", name=op.f("uq_setting_key")),
        schema="core",
    )
    op.create_table(
        "customer_alias",
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("raw_name", sa.Text(), nullable=False),
        sa.Column("normalised_key", sa.Text(), nullable=False),
        sa.Column("customer_id", sa.BigInteger(), nullable=True),
        sa.Column("match_type", sa.Text(), nullable=True),
        sa.Column("confirmed_by", sa.BigInteger(), nullable=True),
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
        sa.CheckConstraint(
            "match_type IN ('auto_device', 'manual', 'suggested')",
            name=op.f("ck_customer_alias_match_type"),
        ),
        sa.CheckConstraint(
            "source IN ('invoice_3dt', 'ax', 'unit_listing')", name=op.f("ck_customer_alias_source")
        ),
        sa.ForeignKeyConstraint(
            ["confirmed_by"],
            ["core.app_user.id"],
            name=op.f("fk_customer_alias_confirmed_by_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["core.customer.id"],
            name=op.f("fk_customer_alias_customer_id_customer"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_alias")),
        sa.UniqueConstraint(
            "source", "normalised_key", name=op.f("uq_customer_alias_source_normalised_key")
        ),
        schema="core",
    )
    op.create_index(
        op.f("ix_customer_alias_customer_id"),
        "customer_alias",
        ["customer_id"],
        unique=False,
        schema="core",
    )
    op.create_table(
        "period",
        sa.Column("period", sa.Date(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'open'"), nullable=False),
        sa.Column("locked_by", sa.BigInteger(), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint(
            "status IN ('open', 'in_review', 'locked')", name=op.f("ck_period_status")
        ),
        sa.CheckConstraint("extract(day from period) = 1", name=op.f("ck_period_first_of_month")),
        sa.ForeignKeyConstraint(
            ["locked_by"], ["core.app_user.id"], name=op.f("fk_period_locked_by_app_user")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_period")),
        sa.UniqueConstraint("period", name=op.f("uq_period_period")),
        schema="core",
    )
    op.create_table(
        "rule_set",
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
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
            ["created_by"], ["core.app_user.id"], name=op.f("fk_rule_set_created_by_app_user")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rule_set")),
        sa.UniqueConstraint("version", name=op.f("uq_rule_set_version")),
        schema="core",
    )
    op.create_table(
        "rule",
        sa.Column("rule_set_id", sa.BigInteger(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("pattern", sa.Text(), nullable=False),
        sa.Column("field", sa.Text(), server_default=sa.text("'3dt_company'"), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=True),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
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
        sa.CheckConstraint(
            "category IN ('disregard', 'routes', 'template', 'standby', 'once')",
            name=op.f("ck_rule_category"),
        ),
        sa.CheckConstraint(
            "extract(day from valid_from) = 1", name=op.f("ck_rule_valid_from_first_of_month")
        ),
        sa.CheckConstraint(
            "extract(day from valid_to) = 1", name=op.f("ck_rule_valid_to_first_of_month")
        ),
        sa.ForeignKeyConstraint(
            ["rule_set_id"],
            ["core.rule_set.id"],
            name=op.f("fk_rule_rule_set_id_rule_set"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rule")),
        sa.UniqueConstraint(
            "rule_set_id",
            "category",
            "position",
            name=op.f("uq_rule_rule_set_id_category_position"),
        ),
        schema="core",
    )


def downgrade() -> None:
    op.drop_table("rule", schema="core")
    op.drop_table("rule_set", schema="core")
    op.drop_table("period", schema="core")
    op.drop_index(op.f("ix_customer_alias_customer_id"), table_name="customer_alias", schema="core")
    op.drop_table("customer_alias", schema="core")
    op.drop_table("setting", schema="core")
    op.drop_index("ix_login_attempt_email_hash_at", table_name="login_attempt", schema="core")
    op.drop_table("login_attempt", schema="core")
    op.drop_table("invoice_region", schema="core")
    op.drop_table("import_profile", schema="core")
    op.drop_table("customer", schema="core")
