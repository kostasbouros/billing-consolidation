"""a device may be inactive and not billed (ADR 0015)

Only widens the check on recon.device_result.outcome, so the version before this one keeps
working. The downgrade refuses, by the narrower check, while a stored run has the new outcome.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-25 12:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BEFORE = (
    "'matched_id', 'matched_vehicle', 'routes', 'template', 'standby', 'once', "
    "'ended_line_still_invoiced', 'unexplained', 'ax_only'"
)


def _check(values: str) -> None:
    name = op.f("ck_device_result_outcome")
    op.drop_constraint(name, "device_result", schema="recon", type_="check")
    op.create_check_constraint(name, "device_result", f"outcome IN ({values})", schema="recon")


def upgrade() -> None:
    _check(f"{BEFORE}, 'inactive_not_billed'")


def downgrade() -> None:
    _check(BEFORE)
