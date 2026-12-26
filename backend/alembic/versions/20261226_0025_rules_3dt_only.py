"""own rules for only the 3DT devices without a match (ADR 0018)

Only widens a check, so no stored rule changes. The version before this one would apply a rule with
'td_only' to every device, so do not go back to it while one exists: the downgrade refuses, by the
narrower check.

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-26 18:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NAME = "ck_rule_applies_to"


def _check(values: str) -> None:
    op.drop_constraint(op.f(NAME), "rule", schema="core", type_="check")
    op.create_check_constraint(op.f(NAME), "rule", f"applies_to IN ({values})", schema="core")


def upgrade() -> None:
    _check("'all', 'no_match', 'td_only'")


def downgrade() -> None:
    _check("'all', 'no_match'")
