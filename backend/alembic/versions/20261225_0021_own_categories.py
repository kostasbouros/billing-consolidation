"""categories made by users (ADR 0016)

Only adds tables and columns, and widens checks, so the version before this one keeps working: it
does not know the category 'own' and its rules' pattern matches nothing. Runs already stored have
no category, and months already published no count. The downgrade refuses, by the narrower checks,
while a rule or a stored run uses an own category.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-25 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RULE_CATEGORIES = "'disregard', 'routes', 'template', 'standby', 'once'"
OUTCOMES = (
    "'matched_id', 'matched_vehicle', 'routes', 'template', 'standby', 'once', "
    "'ended_line_still_invoiced', 'unexplained', 'ax_only', 'inactive_not_billed'"
)
FINDINGS = (
    "'g4s_internal', 'routes', 'template', 'standby', 'once', 'vehicle_billed_other_serial', "
    "'vehicle_billed_no_serial', 'ax_line_not_charged', 'not_invoiced_anywhere'"
)
CATEGORY = "core.rule_category.id"
RESULTS = ("device_result", "active_unit_finding")


def _check(schema: str, table: str, column: str, values: str) -> None:
    name = op.f(f"ck_{table}_{column}")
    op.drop_constraint(name, table, schema=schema, type_="check")
    op.create_check_constraint(name, table, f"{column} IN ({values})", schema=schema)


def _id_and_times() -> list[sa.Column[object]]:
    now = sa.text("now()")
    return [
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "rule_category",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("name_el", sa.Text(), nullable=False),
        sa.Column("name_en", sa.Text(), nullable=False),
        *_id_and_times(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rule_category")),
        sa.UniqueConstraint("key", name=op.f("uq_rule_category_key")),
        schema="core",
    )
    op.create_table(
        "rule_set_category",
        sa.Column("rule_set_id", sa.BigInteger(), nullable=False),
        sa.Column("category_id", sa.BigInteger(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["rule_set_id"],
            ["core.rule_set.id"],
            name=op.f("fk_rule_set_category_rule_set_id_rule_set"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            [CATEGORY],
            name=op.f("fk_rule_set_category_category_id_rule_category"),
        ),
        sa.PrimaryKeyConstraint("rule_set_id", "category_id", name=op.f("pk_rule_set_category")),
        schema="core",
    )

    op.add_column("rule", sa.Column("own_category_id", sa.BigInteger()), schema="core")
    op.add_column(
        "rule",
        sa.Column("applies_to", sa.Text(), server_default=sa.text("'all'"), nullable=False),
        schema="core",
    )
    op.create_foreign_key(
        op.f("fk_rule_own_category_id_rule_category"),
        "rule",
        "rule_category",
        ["own_category_id"],
        ["id"],
        source_schema="core",
        referent_schema="core",
    )
    _check("core", "rule", "category", f"{RULE_CATEGORIES}, 'own'")
    op.create_check_constraint(
        op.f("ck_rule_applies_to"), "rule", "applies_to IN ('all', 'no_match')", schema="core"
    )
    op.create_check_constraint(
        op.f("ck_rule_own_category"),
        "rule",
        "(category = 'own') = (own_category_id IS NOT NULL)",
        schema="core",
    )

    for table in RESULTS:
        op.add_column(table, sa.Column("category_id", sa.BigInteger()), schema="recon")
        op.create_foreign_key(
            op.f(f"fk_{table}_category_id_rule_category"),
            table,
            "rule_category",
            ["category_id"],
            ["id"],
            source_schema="recon",
            referent_schema="core",
        )
    _check("recon", "device_result", "outcome", f"{OUTCOMES}, 'own_category'")
    _check("recon", "active_unit_finding", "finding", f"{FINDINGS}, 'own_category'")
    op.add_column(
        "customer_result",
        sa.Column("own_category", sa.Integer(), server_default=sa.text("0"), nullable=False),
        schema="recon",
    )
    op.add_column("period_kpi", sa.Column("own_category", sa.Integer()), schema="recon")


def downgrade() -> None:
    _check("recon", "active_unit_finding", "finding", FINDINGS)
    _check("recon", "device_result", "outcome", OUTCOMES)
    _check("core", "rule", "category", RULE_CATEGORIES)
    op.drop_column("period_kpi", "own_category", schema="recon")
    op.drop_column("customer_result", "own_category", schema="recon")
    for table in RESULTS:
        op.drop_column(table, "category_id", schema="recon")
    for name in ("own_category", "applies_to"):
        op.drop_constraint(op.f(f"ck_rule_{name}"), "rule", schema="core", type_="check")
    op.drop_column("rule", "applies_to", schema="core")
    op.drop_column("rule", "own_category_id", schema="core")
    op.drop_table("rule_set_category", schema="core")
    op.drop_table("rule_category", schema="core")
