"""remove files and months, match columns by hand

Removal (ADR 0009): a review case outlives its month and the run it was seen in, and deleting a
file or a run finds the rows that point at it through an index.
Matching (ADR 0010): the needs_mapping status, the match a file was read with, the saved matches,
and which columns of the import profiles are required.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-24 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_STATUSES = "'uploaded', 'validating', 'needs_review', 'ready', 'failed', 'superseded'"
NEW_STATUSES = (
    "'uploaded', 'validating', 'needs_mapping', 'needs_review', 'ready', 'failed', 'superseded'"
)
INDEXES = (
    ("core", "review_case_period", "run_id"),
    ("recon", "billing_overdue_line", "ax_line_id"),
    ("recon", "recon_run", "unit_batch_id"),
)
# Fields a file must have, per source; written out here so that this migration never changes.
REQUIRED = {
    "invoice_3dt": ["invoice", "unit_name", "imei", "company", "service_name"],
    "ax": [
        "agreement",
        "line_no",
        "serial",
        "vehicle_plate",
        "billing_customer_code",
        "billing_customer_name",
        "job_number",
        "line_property",
        "billing_frequency",
        "last_invoice_date",
        "service_start",
        "service_end",
        "product",
    ],
    "unit_listing": ["identifier", "company", "unit_name", "status", "product_info"],
}
EITHER = {"unit_listing": '[["last_data_elapsed_days", "last_data_received"]]'}


def _status_check(statuses: str) -> None:
    name = op.f("ck_import_batch_status")
    op.drop_constraint(name, "import_batch", schema="staging")
    op.create_check_constraint(name, "import_batch", f"status IN ({statuses})", schema="staging")


def upgrade() -> None:
    op.drop_constraint(op.f("fk_review_case_opened_in_period_period"), "review_case", schema="core")
    op.drop_constraint(
        op.f("fk_review_case_period_period_period"), "review_case_period", schema="core"
    )
    run_fk = op.f("fk_review_case_period_run_id_recon_run")
    op.drop_constraint(run_fk, "review_case_period", schema="core")
    op.alter_column("review_case_period", "run_id", nullable=True, schema="core")
    op.create_foreign_key(
        run_fk,
        "review_case_period",
        "recon_run",
        ["run_id"],
        ["id"],
        source_schema="core",
        referent_schema="recon",
        ondelete="SET NULL",
    )
    for schema, table, column in INDEXES:
        op.create_index(op.f(f"ix_{table}_{column}"), table, [column], schema=schema)

    _status_check(NEW_STATUSES)
    op.add_column(
        "import_batch",
        sa.Column("column_match", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        schema="staging",
    )
    now = sa.text("now()")
    op.create_table(
        "import_match",
        sa.Column("source_type", sa.Text(), nullable=False),
        sa.Column("headings_key", sa.Text(), nullable=False),
        sa.Column("header_row", sa.Integer(), nullable=False),
        sa.Column("columns", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.CheckConstraint(
            "source_type IN ('invoice_3dt', 'ax', 'unit_listing')",
            name=op.f("ck_import_match_source_type"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["core.app_user.id"], name=op.f("fk_import_match_created_by_app_user")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_match")),
        sa.UniqueConstraint("headings_key", name=op.f("uq_import_match_headings_key")),
        schema="core",
    )
    for source, fields in REQUIRED.items():
        op.execute(
            sa.text(
                """
                UPDATE core.import_profile SET definition = definition || jsonb_build_object(
                    'either', CAST(:either AS jsonb),
                    'columns', (
                        SELECT jsonb_agg(
                            c || jsonb_build_object('required', c ->> 'field' = ANY(:fields))
                            ORDER BY n)
                        FROM jsonb_array_elements(definition -> 'columns') WITH ORDINALITY t(c, n)
                    ))
                WHERE source_type = :source
                """
            ).bindparams(
                sa.bindparam("fields", fields, type_=postgresql.ARRAY(sa.Text())),
                either=EITHER.get(source, "[]"),
                source=source,
            )
        )


def downgrade() -> None:
    op.execute(
        """
        UPDATE core.import_profile SET definition = (definition - 'either') || jsonb_build_object(
            'columns', (
                SELECT jsonb_agg(c - 'required' ORDER BY n)
                FROM jsonb_array_elements(definition -> 'columns') WITH ORDINALITY t(c, n)
            ))
        """
    )
    op.drop_table("import_match", schema="core")
    op.drop_column("import_batch", "column_match", schema="staging")
    op.execute("UPDATE staging.import_batch SET status = 'failed' WHERE status = 'needs_mapping'")
    _status_check(OLD_STATUSES)

    for schema, table, column in INDEXES:
        op.drop_index(op.f(f"ix_{table}_{column}"), table_name=table, schema=schema)
    # The old links need a run and a month to point at: a waiting link goes, a month comes back.
    op.execute("DELETE FROM core.review_case_period WHERE run_id IS NULL")
    op.execute(
        "INSERT INTO core.period (period) SELECT DISTINCT opened_in_period FROM core.review_case "
        "ON CONFLICT DO NOTHING"
    )
    run_fk = op.f("fk_review_case_period_run_id_recon_run")
    op.drop_constraint(run_fk, "review_case_period", schema="core")
    op.alter_column("review_case_period", "run_id", nullable=False, schema="core")
    op.create_foreign_key(
        run_fk,
        "review_case_period",
        "recon_run",
        ["run_id"],
        ["id"],
        source_schema="core",
        referent_schema="recon",
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        op.f("fk_review_case_period_period_period"),
        "review_case_period",
        "period",
        ["period"],
        ["period"],
        source_schema="core",
        referent_schema="core",
    )
    op.create_foreign_key(
        op.f("fk_review_case_opened_in_period_period"),
        "review_case",
        "period",
        ["opened_in_period"],
        ["period"],
        source_schema="core",
        referent_schema="core",
    )
