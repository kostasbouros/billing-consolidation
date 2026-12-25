"""own categories in the reporting views (ADR 0016)

device_month gets the number of the device's category, customer_month the count of the outcome
own_category, both as last columns, so a Power BI report made before keeps working. The new view
rule_category holds the names. 0012 granted the views that existed then, so the new one has its
own grant.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-25 21:30:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLE = "portal_reporting"

DEVICE = """
    SELECT r.period, d.run_id, d.device_key, d.outcome, d.on_invoice, d.on_ax,
           d.customer_key, d.customer_from_ax, d.td_region, d.td_services, d.td_invoice_no,
           d.ax_billing_customer_code, d.ax_entities, d.ax_products, d.review_reason,
           d.probable_swap, d.unexplained_group, d.unit_status, d.last_data_days,
           d.unit_model, d.created_date{more}
    FROM recon.device_result d
    JOIN recon.recon_run r ON r.id = d.run_id AND r.status = 'published'
"""
CUSTOMER = """
    SELECT r.period, c.run_id, c.customer_key, c.customer_from_ax, cu.name AS customer_name,
           cu.segment, cu.is_internal, c.td_devices, c.ax_devices, c.matched_id,
           c.matched_vehicle, c.routes, c.template, c.standby, c.once,
           c.ended_line_still_invoiced, c.unexplained, c.ax_only, c.gap, c.flag{more}
    FROM recon.customer_result c
    JOIN recon.recon_run r ON r.id = c.run_id AND r.status = 'published'
    LEFT JOIN core.customer cu ON cu.id = c.customer_id
"""


def upgrade() -> None:
    device = DEVICE.format(more=", d.category_id")
    customer = CUSTOMER.format(more=", c.own_category")
    op.execute(f"CREATE OR REPLACE VIEW reporting.device_month AS {device}")
    op.execute(f"CREATE OR REPLACE VIEW reporting.customer_month AS {customer}")
    op.execute(
        "CREATE VIEW reporting.rule_category AS SELECT id, name_el, name_en FROM core.rule_category"
    )
    op.execute(f"GRANT SELECT ON reporting.rule_category TO {ROLE}")


def downgrade() -> None:
    op.execute("DROP VIEW reporting.rule_category")
    for name, sql in (("device_month", DEVICE), ("customer_month", CUSTOMER)):
        op.execute(f"DROP VIEW reporting.{name}")  # a view cannot lose a column in place
        op.execute(f"CREATE VIEW reporting.{name} AS {sql.format(more='')}")
        op.execute(f"GRANT SELECT ON reporting.{name} TO {ROLE}")
