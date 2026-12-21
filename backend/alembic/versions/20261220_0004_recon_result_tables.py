"""recon result tables

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-20 22:07:41.089533
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS recon")
    op.create_table(
        "recon_run",
        sa.Column("period", sa.Date(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'queued'"), nullable=False),
        sa.Column(
            "td_batch_ids",
            postgresql.ARRAY(sa.BigInteger()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "ax_batch_ids",
            postgresql.ARRAY(sa.BigInteger()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("unit_batch_id", sa.BigInteger(), nullable=True),
        sa.Column("rule_set_id", sa.BigInteger(), nullable=True),
        sa.Column("engine_version", sa.Text(), nullable=False),
        sa.Column("started_by", sa.BigInteger(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_by", sa.BigInteger(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("totals", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("integrity_ok", sa.Boolean(), nullable=True),
        sa.Column("integrity_failures", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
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
            "status IN ('queued', 'running', 'succeeded', 'failed', 'published')",
            name=op.f("ck_recon_run_status"),
        ),
        sa.ForeignKeyConstraint(
            ["period"], ["core.period.period"], name=op.f("fk_recon_run_period_period")
        ),
        sa.ForeignKeyConstraint(
            ["published_by"], ["core.app_user.id"], name=op.f("fk_recon_run_published_by_app_user")
        ),
        sa.ForeignKeyConstraint(
            ["rule_set_id"], ["core.rule_set.id"], name=op.f("fk_recon_run_rule_set_id_rule_set")
        ),
        sa.ForeignKeyConstraint(
            ["started_by"], ["core.app_user.id"], name=op.f("fk_recon_run_started_by_app_user")
        ),
        sa.ForeignKeyConstraint(
            ["unit_batch_id"],
            ["staging.import_batch.id"],
            name=op.f("fk_recon_run_unit_batch_id_import_batch"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recon_run")),
        schema="recon",
    )
    op.create_index(
        op.f("ix_recon_run_period"), "recon_run", ["period"], unique=False, schema="recon"
    )
    op.create_index(
        "uq_recon_run_period_published",
        "recon_run",
        ["period"],
        unique=True,
        schema="recon",
        postgresql_where=sa.text("status = 'published'"),
    )
    op.create_table(
        "active_unit_finding",
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("device_key", sa.Text(), nullable=False),
        sa.Column("finding", sa.Text(), nullable=False),
        sa.Column("company", sa.Text(), nullable=True),
        sa.Column("unit_name", sa.Text(), nullable=True),
        sa.Column("product_type", sa.Text(), nullable=True),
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
            "finding IN ('g4s_internal', 'routes', 'template', 'standby', 'once', 'vehicle_billed_other_serial', 'vehicle_billed_no_serial', 'ax_line_not_charged', 'not_invoiced_anywhere')",  # noqa: E501
            name=op.f("ck_active_unit_finding_finding"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["recon.recon_run.id"],
            name=op.f("fk_active_unit_finding_run_id_recon_run"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_active_unit_finding")),
        schema="recon",
    )
    op.create_index(
        op.f("ix_active_unit_finding_run_id"),
        "active_unit_finding",
        ["run_id"],
        unique=False,
        schema="recon",
    )
    op.create_table(
        "billing_overdue_line",
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("ax_line_id", sa.BigInteger(), nullable=True),
        sa.Column("ax_entity", sa.Text(), nullable=False),
        sa.Column("agreement", sa.Text(), nullable=True),
        sa.Column("line_no", sa.Text(), nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("due", sa.Date(), nullable=True),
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
            "kind IN ('overdue', 'no_last_invoice_date', 'unknown_frequency')",
            name=op.f("ck_billing_overdue_line_kind"),
        ),
        sa.ForeignKeyConstraint(
            ["ax_line_id"],
            ["staging.ax_agreement_line.id"],
            name=op.f("fk_billing_overdue_line_ax_line_id_ax_agreement_line"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["recon.recon_run.id"],
            name=op.f("fk_billing_overdue_line_run_id_recon_run"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_billing_overdue_line")),
        schema="recon",
    )
    op.create_index(
        op.f("ix_billing_overdue_line_run_id"),
        "billing_overdue_line",
        ["run_id"],
        unique=False,
        schema="recon",
    )
    op.create_table(
        "customer_result",
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("customer_key", sa.Text(), nullable=False),
        sa.Column("customer_from_ax", sa.Boolean(), nullable=False),
        sa.Column("customer_id", sa.BigInteger(), nullable=True),
        sa.Column("td_devices", sa.Integer(), nullable=False),
        sa.Column("ax_devices", sa.Integer(), nullable=False),
        sa.Column("matched_id", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("matched_vehicle", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("routes", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("template", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("standby", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("once", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "ended_line_still_invoiced", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("unexplained", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("ax_only", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("gap", sa.Integer(), nullable=False),
        sa.Column("flag", sa.Text(), nullable=False),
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
            ["customer_id"],
            ["core.customer.id"],
            name=op.f("fk_customer_result_customer_id_customer"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["recon.recon_run.id"],
            name=op.f("fk_customer_result_run_id_recon_run"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer_result")),
        sa.UniqueConstraint(
            "run_id",
            "customer_key",
            "customer_from_ax",
            name=op.f("uq_customer_result_run_id_customer_key_customer_from_ax"),
        ),
        schema="recon",
    )
    op.create_index(
        op.f("ix_customer_result_run_id"),
        "customer_result",
        ["run_id"],
        unique=False,
        schema="recon",
    )
    op.create_table(
        "device_result",
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("device_key", sa.Text(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("on_invoice", sa.Boolean(), nullable=False),
        sa.Column("on_ax", sa.Boolean(), nullable=False),
        sa.Column("customer_key", sa.Text(), nullable=False),
        sa.Column("customer_from_ax", sa.Boolean(), nullable=False),
        sa.Column("customer_id", sa.BigInteger(), nullable=True),
        sa.Column("td_region", sa.Text(), nullable=True),
        sa.Column("td_company", sa.Text(), nullable=True),
        sa.Column("td_unit_name", sa.Text(), nullable=True),
        sa.Column(
            "td_services",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("td_invoice_no", sa.Text(), nullable=True),
        sa.Column("ax_billing_customer_code", sa.Text(), nullable=True),
        sa.Column("ax_billing_customer_name", sa.Text(), nullable=True),
        sa.Column("ax_vehicle", sa.Text(), nullable=True),
        sa.Column(
            "ax_entities",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "ax_products",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("review_reason", sa.Text(), nullable=True),
        sa.Column("probable_swap", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("unexplained_group", sa.Text(), nullable=True),
        sa.Column("unit_status", sa.Text(), nullable=True),
        sa.Column("last_data_days", sa.Integer(), nullable=True),
        sa.Column("product_info", sa.Text(), nullable=True),
        sa.Column("unit_model", sa.Text(), nullable=True),
        sa.Column("sim", sa.Text(), nullable=True),
        sa.Column("created_date", sa.DateTime(timezone=True), nullable=True),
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
            "outcome IN ('matched_id', 'matched_vehicle', 'routes', 'template', 'standby', 'once', 'ended_line_still_invoiced', 'unexplained', 'ax_only')",  # noqa: E501
            name=op.f("ck_device_result_outcome"),
        ),
        sa.CheckConstraint(
            "td_region IN ('greece', 'international')", name=op.f("ck_device_result_td_region")
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["core.customer.id"],
            name=op.f("fk_device_result_customer_id_customer"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["recon.recon_run.id"],
            name=op.f("fk_device_result_run_id_recon_run"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_device_result")),
        sa.UniqueConstraint(
            "run_id", "device_key", name=op.f("uq_device_result_run_id_device_key")
        ),
        schema="recon",
    )
    op.create_index(
        op.f("ix_device_result_device_key"),
        "device_result",
        ["device_key"],
        unique=False,
        schema="recon",
    )
    op.create_index(
        op.f("ix_device_result_run_id"), "device_result", ["run_id"], unique=False, schema="recon"
    )
    op.create_index(
        "ix_device_result_run_id_outcome",
        "device_result",
        ["run_id", "outcome"],
        unique=False,
        schema="recon",
    )
    op.create_table(
        "period_kpi",
        sa.Column("period", sa.Date(), nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=True),
        sa.Column("td_units", sa.Integer(), nullable=True),
        sa.Column("ax_units", sa.Integer(), nullable=True),
        sa.Column("matched", sa.Integer(), nullable=True),
        sa.Column("td_only", sa.Integer(), nullable=True),
        sa.Column("ax_only", sa.Integer(), nullable=True),
        sa.Column("routes", sa.Integer(), nullable=True),
        sa.Column("templates", sa.Integer(), nullable=True),
        sa.Column("standby", sa.Integer(), nullable=True),
        sa.Column("once", sa.Integer(), nullable=True),
        sa.Column("name_matched", sa.Integer(), nullable=True),
        sa.Column("ended_line_still_invoiced", sa.Integer(), nullable=True),
        sa.Column("probable_swaps", sa.Integer(), nullable=True),
        sa.Column("td_only_name_match", sa.Integer(), nullable=True),
        sa.Column("ax_only_name_match", sa.Integer(), nullable=True),
        sa.Column("td_only_silent_90d", sa.Integer(), nullable=True),
        sa.Column("ax_vehicles_without_serial", sa.Integer(), nullable=True),
        sa.Column("customers_ok", sa.Integer(), nullable=True),
        sa.Column("customers_gap", sa.Integer(), nullable=True),
        sa.Column("customers_routes", sa.Integer(), nullable=True),
        sa.Column("match_pct", sa.Numeric(precision=5, scale=2), nullable=True),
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
            ["run_id"], ["recon.recon_run.id"], name=op.f("fk_period_kpi_run_id_recon_run")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_period_kpi")),
        sa.UniqueConstraint("period", name=op.f("uq_period_kpi_period")),
        sa.UniqueConstraint("run_id", name=op.f("uq_period_kpi_run_id")),
        schema="recon",
    )


def downgrade() -> None:
    op.drop_table("period_kpi", schema="recon")
    op.drop_index("ix_device_result_run_id_outcome", table_name="device_result", schema="recon")
    op.drop_index(op.f("ix_device_result_run_id"), table_name="device_result", schema="recon")
    op.drop_index(op.f("ix_device_result_device_key"), table_name="device_result", schema="recon")
    op.drop_table("device_result", schema="recon")
    op.drop_index(op.f("ix_customer_result_run_id"), table_name="customer_result", schema="recon")
    op.drop_table("customer_result", schema="recon")
    op.drop_index(
        op.f("ix_billing_overdue_line_run_id"), table_name="billing_overdue_line", schema="recon"
    )
    op.drop_table("billing_overdue_line", schema="recon")
    op.drop_index(
        op.f("ix_active_unit_finding_run_id"), table_name="active_unit_finding", schema="recon"
    )
    op.drop_table("active_unit_finding", schema="recon")
    op.drop_index(
        "uq_recon_run_period_published",
        table_name="recon_run",
        schema="recon",
        postgresql_where=sa.text("status = 'published'"),
    )
    op.drop_index(op.f("ix_recon_run_period"), table_name="recon_run", schema="recon")
    op.drop_table("recon_run", schema="recon")
    op.execute("DROP SCHEMA IF EXISTS recon")
