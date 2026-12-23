"""reporting views

Read-only views for Power BI (phase-10 spec), in their own schema, over published runs only.
The role portal_reporting may read these views and nothing else: a view runs with its owner's
rights, so the role needs no grant on recon, staging, core or audit. The device view leaves out
the columns that name people or vehicles (unit name, 3DT company, SIM, plate, AX customer
name); customer names are in customer_month, by customer. No euro columns (ADR 0001).
A BI login is made by an administrator: CREATE ROLE powerbi LOGIN PASSWORD '...' IN ROLE
portal_reporting (docs/deployment.md). Roles belong to the whole server, so the role is created
only if missing and is not dropped on downgrade.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-23 03:30:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLE = "portal_reporting"

VIEWS = {
    "period_kpi": """
        SELECT period, td_units, ax_units, matched, td_only, ax_only, routes, templates,
               standby, once, name_matched, ended_line_still_invoiced, probable_swaps,
               td_only_name_match, ax_only_name_match, td_only_silent_90d,
               ax_vehicles_without_serial, customers_ok, customers_gap, customers_routes,
               match_pct
        FROM recon.period_kpi
    """,
    "device_month": """
        SELECT r.period, d.run_id, d.device_key, d.outcome, d.on_invoice, d.on_ax,
               d.customer_key, d.customer_from_ax, d.td_region, d.td_services, d.td_invoice_no,
               d.ax_billing_customer_code, d.ax_entities, d.ax_products, d.review_reason,
               d.probable_swap, d.unexplained_group, d.unit_status, d.last_data_days,
               d.unit_model, d.created_date
        FROM recon.device_result d
        JOIN recon.recon_run r ON r.id = d.run_id AND r.status = 'published'
    """,
    "customer_month": """
        SELECT r.period, c.run_id, c.customer_key, c.customer_from_ax, cu.name AS customer_name,
               cu.segment, cu.is_internal, c.td_devices, c.ax_devices, c.matched_id,
               c.matched_vehicle, c.routes, c.template, c.standby, c.once,
               c.ended_line_still_invoiced, c.unexplained, c.ax_only, c.gap, c.flag
        FROM recon.customer_result c
        JOIN recon.recon_run r ON r.id = c.run_id AND r.status = 'published'
        LEFT JOIN core.customer cu ON cu.id = c.customer_id
    """,
    "review_case": """
        SELECT id, subject_type, subject_key, state, opened_in_period, assignee_id, due_date,
               resolution_code, created_at, updated_at
        FROM core.review_case
    """,
}


def upgrade() -> None:
    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{ROLE}') THEN
                CREATE ROLE {ROLE} NOLOGIN;
            END IF;
            EXECUTE format('GRANT {ROLE} TO %I', current_user);
        END
        $$
        """
    )
    op.execute("CREATE SCHEMA reporting")
    for name, sql in VIEWS.items():
        op.execute(f"CREATE VIEW reporting.{name} AS {sql}")
    op.execute(f"GRANT USAGE ON SCHEMA reporting TO {ROLE}")
    op.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA reporting TO {ROLE}")


def downgrade() -> None:
    op.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA reporting FROM {ROLE}")
    op.execute(f"REVOKE USAGE ON SCHEMA reporting FROM {ROLE}")
    op.execute("DROP SCHEMA reporting CASCADE")
