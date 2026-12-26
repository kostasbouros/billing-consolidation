"""distributors in the reporting views (ADR 0017)

device_month gets the number of the device's distributor as its last column, so a Power BI report
made before keeps working. The new view distributor holds the names, with its own grant as in 0022.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-26 18:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLE = "portal_reporting"

DEVICE = """
    SELECT r.period, d.run_id, d.device_key, d.outcome, d.on_invoice, d.on_ax,
           d.customer_key, d.customer_from_ax, d.td_region, d.td_services, d.td_invoice_no,
           d.ax_billing_customer_code, d.ax_entities, d.ax_products, d.review_reason,
           d.probable_swap, d.unexplained_group, d.unit_status, d.last_data_days,
           d.unit_model, d.created_date, d.category_id{more}
    FROM recon.device_result d
    JOIN recon.recon_run r ON r.id = d.run_id AND r.status = 'published'
"""


def upgrade() -> None:
    device = DEVICE.format(more=", d.distributor_id")
    op.execute(f"CREATE OR REPLACE VIEW reporting.device_month AS {device}")
    op.execute("CREATE VIEW reporting.distributor AS SELECT id, name FROM core.distributor")
    op.execute(f"GRANT SELECT ON reporting.distributor TO {ROLE}")


def downgrade() -> None:
    op.execute("DROP VIEW reporting.distributor")
    op.execute("DROP VIEW reporting.device_month")  # a view cannot lose a column in place
    op.execute(f"CREATE VIEW reporting.device_month AS {DEVICE.format(more='')}")
    op.execute(f"GRANT SELECT ON reporting.device_month TO {ROLE}")
