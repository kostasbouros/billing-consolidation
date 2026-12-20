"""staging tables

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-20 22:04:23.481028
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS staging")
    op.create_table(
        "import_batch",
        sa.Column("source_type", sa.Text(), nullable=True),
        sa.Column("period", sa.Date(), nullable=False),
        sa.Column("original_filename", sa.Text(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("ax_entity", sa.Text(), nullable=True),
        sa.Column("sheet_names", postgresql.ARRAY(sa.Text()), nullable=True),
        sa.Column("header_row", sa.Integer(), nullable=True),
        sa.Column("detected_period", sa.Date(), nullable=True),
        sa.Column("snapshot_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("row_count", sa.Integer(), nullable=True),
        sa.Column("rejected_count", sa.Integer(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'uploaded'"), nullable=False),
        sa.Column("uploaded_by", sa.BigInteger(), nullable=True),
        sa.Column("confirmed_by", sa.BigInteger(), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("superseded_by", sa.BigInteger(), nullable=True),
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
            name=op.f("ck_import_batch_source_type"),
        ),
        sa.CheckConstraint(
            "status IN ('uploaded', 'validating', 'needs_review', 'ready', 'failed', 'superseded')",
            name=op.f("ck_import_batch_status"),
        ),
        sa.ForeignKeyConstraint(
            ["confirmed_by"],
            ["core.app_user.id"],
            name=op.f("fk_import_batch_confirmed_by_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["period"], ["core.period.period"], name=op.f("fk_import_batch_period_period")
        ),
        sa.ForeignKeyConstraint(
            ["superseded_by"],
            ["staging.import_batch.id"],
            name=op.f("fk_import_batch_superseded_by_import_batch"),
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"], ["core.app_user.id"], name=op.f("fk_import_batch_uploaded_by_app_user")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_batch")),
        schema="staging",
    )
    op.create_index(
        "ix_import_batch_period_source_type_status",
        "import_batch",
        ["period", "source_type", "status"],
        unique=False,
        schema="staging",
    )
    op.create_index(
        "uq_import_batch_sha256_not_failed",
        "import_batch",
        ["sha256"],
        unique=True,
        schema="staging",
        postgresql_where=sa.text("status <> 'failed'"),
    )
    op.create_table(
        "ax_agreement_line",
        sa.Column("ax_entity", sa.Text(), nullable=False),
        sa.Column("ax_entity_label", sa.Text(), nullable=True),
        sa.Column("contract_code", sa.Text(), nullable=True),
        sa.Column("project_group", sa.Text(), nullable=True),
        sa.Column("project_code", sa.Text(), nullable=True),
        sa.Column("project_name", sa.Text(), nullable=True),
        sa.Column("customer_code", sa.Text(), nullable=True),
        sa.Column("billing_customer_code", sa.Text(), nullable=True),
        sa.Column("billing_customer_name", sa.Text(), nullable=True),
        sa.Column("agreement", sa.Text(), nullable=True),
        sa.Column("line_no", sa.Text(), nullable=True),
        sa.Column("job_number", sa.Text(), nullable=True),
        sa.Column("vehicle_description", sa.Text(), nullable=True),
        sa.Column("vehicle_plate", sa.Text(), nullable=True),
        sa.Column("serial", sa.Text(), nullable=True),
        sa.Column("sim", sa.Text(), nullable=True),
        sa.Column("network_provider", sa.Text(), nullable=True),
        sa.Column("service", sa.Text(), nullable=True),
        sa.Column("service_description", sa.Text(), nullable=True),
        sa.Column("line_property", sa.Text(), nullable=True),
        sa.Column("quantity", sa.Float(), nullable=True),
        sa.Column("billing_frequency", sa.Text(), nullable=True),
        sa.Column("last_invoice_code", sa.Text(), nullable=True),
        sa.Column("last_invoice_date", sa.Date(), nullable=True),
        sa.Column("suspended", sa.Text(), nullable=True),
        sa.Column("postponed", sa.Text(), nullable=True),
        sa.Column("service_start", sa.Date(), nullable=True),
        sa.Column("service_end", sa.Date(), nullable=True),
        sa.Column("manager", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=True),
        sa.Column("business_line", sa.Text(), nullable=True),
        sa.Column("product", sa.Text(), nullable=True),
        sa.Column("trans_type", sa.Text(), nullable=True),
        sa.Column("batch_id", sa.BigInteger(), nullable=False),
        sa.Column("source_row", sa.Integer(), nullable=False),
        sa.Column("device_key", sa.Text(), nullable=True),
        sa.Column("vehicle_key", sa.Text(), nullable=True),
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
            ["batch_id"],
            ["staging.import_batch.id"],
            name=op.f("fk_ax_agreement_line_batch_id_import_batch"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ax_agreement_line")),
        sa.UniqueConstraint(
            "batch_id",
            "agreement",
            "line_no",
            name=op.f("uq_ax_agreement_line_batch_id_agreement_line_no"),
        ),
        schema="staging",
    )
    op.create_index(
        op.f("ix_ax_agreement_line_batch_id"),
        "ax_agreement_line",
        ["batch_id"],
        unique=False,
        schema="staging",
    )
    op.create_index(
        op.f("ix_ax_agreement_line_device_key"),
        "ax_agreement_line",
        ["device_key"],
        unique=False,
        schema="staging",
    )
    op.create_index(
        op.f("ix_ax_agreement_line_vehicle_key"),
        "ax_agreement_line",
        ["vehicle_key"],
        unique=False,
        schema="staging",
    )
    op.create_table(
        "import_issue",
        sa.Column("batch_id", sa.BigInteger(), nullable=False),
        sa.Column("severity", sa.Text(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("sheet", sa.Text(), nullable=True),
        sa.Column("row", sa.Integer(), nullable=True),
        sa.Column("column_name", sa.Text(), nullable=True),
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
            "severity IN ('info', 'warning', 'error')", name=op.f("ck_import_issue_severity")
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["staging.import_batch.id"],
            name=op.f("fk_import_issue_batch_id_import_batch"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_issue")),
        schema="staging",
    )
    op.create_index(
        op.f("ix_import_issue_batch_id"),
        "import_issue",
        ["batch_id"],
        unique=False,
        schema="staging",
    )
    op.create_table(
        "td_invoice_line",
        sa.Column("period", sa.Date(), nullable=False),
        sa.Column("invoice", sa.Text(), nullable=True),
        sa.Column("unit_name", sa.Text(), nullable=True),
        sa.Column("imei", sa.Text(), nullable=True),
        sa.Column("company", sa.Text(), nullable=True),
        sa.Column("service_name", sa.Text(), nullable=True),
        sa.Column("hours_month", sa.Float(), nullable=True),
        sa.Column("active_hours", sa.Float(), nullable=True),
        sa.Column("active_time_pct", sa.Float(), nullable=True),
        sa.Column("start_utc", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_utc", sa.DateTime(timezone=True), nullable=True),
        sa.Column("batch_id", sa.BigInteger(), nullable=False),
        sa.Column("source_row", sa.Integer(), nullable=False),
        sa.Column("device_key", sa.Text(), nullable=True),
        sa.Column("vehicle_key", sa.Text(), nullable=True),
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
            ["batch_id"],
            ["staging.import_batch.id"],
            name=op.f("fk_td_invoice_line_batch_id_import_batch"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_td_invoice_line")),
        schema="staging",
    )
    op.create_index(
        op.f("ix_td_invoice_line_batch_id"),
        "td_invoice_line",
        ["batch_id"],
        unique=False,
        schema="staging",
    )
    op.create_index(
        op.f("ix_td_invoice_line_device_key"),
        "td_invoice_line",
        ["device_key"],
        unique=False,
        schema="staging",
    )
    op.create_index(
        op.f("ix_td_invoice_line_vehicle_key"),
        "td_invoice_line",
        ["vehicle_key"],
        unique=False,
        schema="staging",
    )
    op.create_table(
        "unit_snapshot_row",
        sa.Column("snapshot_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("company", sa.Text(), nullable=True),
        sa.Column("unit_name", sa.Text(), nullable=True),
        sa.Column("unit_group", sa.Text(), nullable=True),
        sa.Column("identifier", sa.Text(), nullable=True),
        sa.Column("last_data_received", sa.DateTime(timezone=True), nullable=True),
        sa.Column("unit_sim", sa.Text(), nullable=True),
        sa.Column("last_data_elapsed_days", sa.Integer(), nullable=True),
        sa.Column("tags", sa.Text(), nullable=True),
        sa.Column("product_type", sa.Text(), nullable=True),
        sa.Column("make", sa.Text(), nullable=True),
        sa.Column("product_info", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=True),
        sa.Column("created_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("unit_model", sa.Text(), nullable=True),
        sa.Column("date_allocated", sa.DateTime(timezone=True), nullable=True),
        sa.Column("batch_id", sa.BigInteger(), nullable=False),
        sa.Column("source_row", sa.Integer(), nullable=False),
        sa.Column("device_key", sa.Text(), nullable=True),
        sa.Column("vehicle_key", sa.Text(), nullable=True),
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
            ["batch_id"],
            ["staging.import_batch.id"],
            name=op.f("fk_unit_snapshot_row_batch_id_import_batch"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_unit_snapshot_row")),
        schema="staging",
    )
    op.create_index(
        op.f("ix_unit_snapshot_row_batch_id"),
        "unit_snapshot_row",
        ["batch_id"],
        unique=False,
        schema="staging",
    )
    op.create_index(
        op.f("ix_unit_snapshot_row_device_key"),
        "unit_snapshot_row",
        ["device_key"],
        unique=False,
        schema="staging",
    )
    op.create_index(
        op.f("ix_unit_snapshot_row_vehicle_key"),
        "unit_snapshot_row",
        ["vehicle_key"],
        unique=False,
        schema="staging",
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_unit_snapshot_row_vehicle_key"), table_name="unit_snapshot_row", schema="staging"
    )
    op.drop_index(
        op.f("ix_unit_snapshot_row_device_key"), table_name="unit_snapshot_row", schema="staging"
    )
    op.drop_index(
        op.f("ix_unit_snapshot_row_batch_id"), table_name="unit_snapshot_row", schema="staging"
    )
    op.drop_table("unit_snapshot_row", schema="staging")
    op.drop_index(
        op.f("ix_td_invoice_line_vehicle_key"), table_name="td_invoice_line", schema="staging"
    )
    op.drop_index(
        op.f("ix_td_invoice_line_device_key"), table_name="td_invoice_line", schema="staging"
    )
    op.drop_index(
        op.f("ix_td_invoice_line_batch_id"), table_name="td_invoice_line", schema="staging"
    )
    op.drop_table("td_invoice_line", schema="staging")
    op.drop_index(op.f("ix_import_issue_batch_id"), table_name="import_issue", schema="staging")
    op.drop_table("import_issue", schema="staging")
    op.drop_index(
        op.f("ix_ax_agreement_line_vehicle_key"), table_name="ax_agreement_line", schema="staging"
    )
    op.drop_index(
        op.f("ix_ax_agreement_line_device_key"), table_name="ax_agreement_line", schema="staging"
    )
    op.drop_index(
        op.f("ix_ax_agreement_line_batch_id"), table_name="ax_agreement_line", schema="staging"
    )
    op.drop_table("ax_agreement_line", schema="staging")
    op.drop_index(
        "uq_import_batch_sha256_not_failed",
        table_name="import_batch",
        schema="staging",
        postgresql_where=sa.text("status <> 'failed'"),
    )
    op.drop_index(
        "ix_import_batch_period_source_type_status", table_name="import_batch", schema="staging"
    )
    op.drop_table("import_batch", schema="staging")
    op.execute("DROP SCHEMA IF EXISTS staging")
