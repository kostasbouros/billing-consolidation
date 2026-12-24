"""default dashboard heights

The default dashboard cut off its own content: the KPI cards hid the percentage and the outcome bar
showed two of its rows. This gives a seeded default the taller layout, only where it is still the
seeded one: an Administrator's edits and the users' own copies stay as they are.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-23 22:00:00
"""

import json
from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa

from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KPIS = (
    "td_devices",
    "matched",
    "unexplained",
    "ended_line_still_invoiced",
    "ax_only",
    "active_not_billed",
)

# id, type, config, x, w, then (y, h) before and after. Written out, not imported from the app, so
# a later change of the default cannot change what this migration does.
_WIDGETS: tuple[
    tuple[str, str, dict[str, Any], int, int, tuple[int, int], tuple[int, int]], ...
] = (
    *((f"kpi-{k}", "kpi_card", {"kpi": k}, 2 * i, 2, (0, 2), (0, 3)) for i, k in enumerate(_KPIS)),
    ("outcome-bar", "outcome_bar", {}, 0, 12, (2, 3), (3, 7)),
    ("trend", "trend_12m", {}, 0, 7, (5, 5), (10, 9)),
    ("top-customers", "top_customers_by_gap", {"n": 10}, 7, 5, (5, 5), (10, 9)),
    ("unexplained", "unexplained_matrix", {}, 0, 6, (10, 4), (19, 4)),
    ("imports", "import_status", {}, 6, 6, (10, 4), (19, 4)),
)


def _layout(after: bool) -> str:
    widgets = []
    for id_, type_, config, x, w, old, new in _WIDGETS:
        y, h = new if after else old
        widgets.append(
            {
                "id": id_,
                "type": type_,
                "version": 1,
                "config": config,
                "x": x,
                "y": y,
                "w": w,
                "h": h,
            }
        )
    return json.dumps({"widgets": widgets})


def _replace(old: str, new: str) -> None:
    op.get_bind().execute(
        sa.text(
            "UPDATE core.dashboard SET layout = CAST(:new AS jsonb) "
            "WHERE is_system_default AND layout = CAST(:old AS jsonb)"
        ),
        {"old": old, "new": new},
    )


def upgrade() -> None:
    _replace(_layout(after=False), _layout(after=True))


def downgrade() -> None:
    _replace(_layout(after=True), _layout(after=False))
