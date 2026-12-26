"""recon schema (plan 4.3): run results, filled by the Phase 4 run job from app.recon.

Columns follow the engine's result types. customer_key is the engine's customer_id: the AX
billing code when customer_from_ax, else the 3DT company. No euro columns (ADR 0001).
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base, IdTimestamps
from app.db.models.core import (
    CATEGORY_FK,
    DISTRIBUTOR_FK,
    REGIONS,
    USER_FK,
    RuleCategory,
    one_of,
)

SCHEMA = "recon"
RUN_STATUSES = ("queued", "running", "succeeded", "failed", "published")
# app.recon.engine.Outcome
OUTCOMES = (
    "matched_id",
    "matched_vehicle",
    "routes",
    "template",
    "standby",
    "once",
    "ended_line_still_invoiced",
    "unexplained",
    "ax_only",
    "inactive_not_billed",
    "own_category",
)
# app.recon.engine.ActiveFinding
ACTIVE_FINDINGS = (
    "g4s_internal",
    "routes",
    "template",
    "standby",
    "once",
    "vehicle_billed_other_serial",
    "vehicle_billed_no_serial",
    "ax_line_not_charged",
    "not_invoiced_anywhere",
    "own_category",
)
BILLING_FLAG_KINDS = ("overdue", "no_last_invoice_date", "unknown_frequency")
RUN_FK = "recon.recon_run.id"


def _run_id() -> Mapped[int]:
    return mapped_column(BigInteger, ForeignKey(RUN_FK, ondelete="CASCADE"), index=True)


class ReconRun(IdTimestamps, Base):
    __tablename__ = "recon_run"
    __table_args__ = (
        one_of("status", RUN_STATUSES),
        # The period's official run.
        Index(
            "uq_recon_run_period_published",
            "period",
            unique=True,
            postgresql_where=text("status = 'published'"),
        ),
        {"schema": SCHEMA},
    )

    period: Mapped[date] = mapped_column(Date, ForeignKey("core.period.period"), index=True)
    status: Mapped[str] = mapped_column(Text, server_default=text("'queued'"))
    td_batch_ids: Mapped[list[int]] = mapped_column(ARRAY(BigInteger), server_default=text("'{}'"))
    ax_batch_ids: Mapped[list[int]] = mapped_column(ARRAY(BigInteger), server_default=text("'{}'"))
    # The newest of unit_batch_ids.
    unit_batch_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("staging.import_batch.id"), index=True
    )
    unit_batch_ids: Mapped[list[int]] = mapped_column(
        ARRAY(BigInteger), server_default=text("'{}'")
    )
    rule_set_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.rule_set.id"))
    engine_version: Mapped[str] = mapped_column(Text)
    started_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(USER_FK))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(USER_FK))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    totals: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    integrity_ok: Mapped[bool | None] = mapped_column(Boolean)
    # check name -> what is wrong, in counts only (app.recon.engine.IntegrityReport)
    integrity_failures: Mapped[dict[str, str] | None] = mapped_column(JSONB)


class DeviceResult(IdTimestamps, Base):
    """app.recon.engine.DeviceResult, one row per device per run."""

    __tablename__ = "device_result"
    __table_args__ = (
        UniqueConstraint("run_id", "device_key"),
        Index("ix_device_result_run_id_outcome", "run_id", "outcome"),
        one_of("outcome", OUTCOMES),
        one_of("td_region", REGIONS),
        {"schema": SCHEMA},
    )

    run_id: Mapped[int] = _run_id()
    device_key: Mapped[str] = mapped_column(Text, index=True)
    outcome: Mapped[str] = mapped_column(Text)
    on_invoice: Mapped[bool] = mapped_column(Boolean)
    on_ax: Mapped[bool] = mapped_column(Boolean)
    customer_key: Mapped[str] = mapped_column(Text)
    customer_from_ax: Mapped[bool] = mapped_column(Boolean)
    customer_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.customer.id"))
    td_region: Mapped[str | None] = mapped_column(Text)
    td_company: Mapped[str | None] = mapped_column(Text)
    td_unit_name: Mapped[str | None] = mapped_column(Text)
    td_services: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    td_invoice_no: Mapped[str | None] = mapped_column(Text)
    ax_billing_customer_code: Mapped[str | None] = mapped_column(Text)
    ax_billing_customer_name: Mapped[str | None] = mapped_column(Text)
    ax_vehicle: Mapped[str | None] = mapped_column(Text)
    ax_entities: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    ax_products: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    review_reason: Mapped[str | None] = mapped_column(Text)
    probable_swap: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    unexplained_group: Mapped[str | None] = mapped_column(Text)
    unit_status: Mapped[str | None] = mapped_column(Text)
    last_data_days: Mapped[int | None] = mapped_column(Integer)
    product_info: Mapped[str | None] = mapped_column(Text)
    unit_model: Mapped[str | None] = mapped_column(Text)
    sim: Mapped[str | None] = mapped_column(Text)
    created_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # app.recon.distributors
    distributor_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(DISTRIBUTOR_FK))
    # The category users made that it falls in, beside its outcome (ADR 0016).
    category_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(CATEGORY_FK))
    own_category: Mapped[RuleCategory | None] = relationship(lazy="joined")

    @property
    def category(self) -> str | None:
        return self.own_category.key if self.own_category else None


class CustomerResult(IdTimestamps, Base):
    """app.recon.engine.CustomerResult, with one count column per outcome."""

    __tablename__ = "customer_result"
    __table_args__ = (
        UniqueConstraint("run_id", "customer_key", "customer_from_ax"),
        {"schema": SCHEMA},
    )

    run_id: Mapped[int] = _run_id()
    customer_key: Mapped[str] = mapped_column(Text)
    customer_from_ax: Mapped[bool] = mapped_column(Boolean)
    customer_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("core.customer.id"))
    td_devices: Mapped[int] = mapped_column(Integer)
    ax_devices: Mapped[int] = mapped_column(Integer)
    matched_id: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    matched_vehicle: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    routes: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    template: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    standby: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    once: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    ended_line_still_invoiced: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    unexplained: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    ax_only: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    own_category: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    gap: Mapped[int] = mapped_column(Integer)  # unexplained - ax_only
    flag: Mapped[str] = mapped_column(Text)


class ActiveUnitFinding(IdTimestamps, Base):
    """app.recon.engine.ActiveUnitResult (step 7)."""

    __tablename__ = "active_unit_finding"
    __table_args__ = (one_of("finding", ACTIVE_FINDINGS), {"schema": SCHEMA})

    run_id: Mapped[int] = _run_id()
    device_key: Mapped[str] = mapped_column(Text)
    finding: Mapped[str] = mapped_column(Text)
    company: Mapped[str | None] = mapped_column(Text)
    unit_name: Mapped[str | None] = mapped_column(Text)
    product_type: Mapped[str | None] = mapped_column(Text)
    distributor_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(DISTRIBUTOR_FK))
    category_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(CATEGORY_FK))
    own_category: Mapped[RuleCategory | None] = relationship(lazy="joined")

    @property
    def category(self) -> str | None:
        return self.own_category.key if self.own_category else None


class BillingOverdueLine(IdTimestamps, Base):
    """app.recon.billing.BillingFlag (step 10), pointing back at the staged AX line."""

    __tablename__ = "billing_overdue_line"
    __table_args__ = (one_of("kind", BILLING_FLAG_KINDS), {"schema": SCHEMA})

    run_id: Mapped[int] = _run_id()
    ax_line_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("staging.ax_agreement_line.id"), index=True
    )
    ax_entity: Mapped[str] = mapped_column(Text)
    agreement: Mapped[str | None] = mapped_column(Text)
    line_no: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    due: Mapped[date | None] = mapped_column(Date)


class PeriodKpi(IdTimestamps, Base):
    """Headline counts per period for the trend charts: the dash_history.csv columns of
    monthly_recon.py, plus match % and ended_line_still_invoiced. run_id is NULL for history
    imported from dash_history.csv; those rows may lack the newer columns."""

    __tablename__ = "period_kpi"
    __table_args__ = {"schema": SCHEMA}

    period: Mapped[date] = mapped_column(Date, unique=True)
    run_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(RUN_FK), unique=True)
    td_units: Mapped[int | None] = mapped_column(Integer)
    ax_units: Mapped[int | None] = mapped_column(Integer)
    matched: Mapped[int | None] = mapped_column(Integer)
    td_only: Mapped[int | None] = mapped_column(Integer)
    ax_only: Mapped[int | None] = mapped_column(Integer)
    routes: Mapped[int | None] = mapped_column(Integer)
    templates: Mapped[int | None] = mapped_column(Integer)
    standby: Mapped[int | None] = mapped_column(Integer)
    once: Mapped[int | None] = mapped_column(Integer)
    name_matched: Mapped[int | None] = mapped_column(Integer)
    ended_line_still_invoiced: Mapped[int | None] = mapped_column(Integer)
    probable_swaps: Mapped[int | None] = mapped_column(Integer)
    td_only_name_match: Mapped[int | None] = mapped_column(Integer)
    ax_only_name_match: Mapped[int | None] = mapped_column(Integer)
    td_only_silent_90d: Mapped[int | None] = mapped_column(Integer)
    ax_vehicles_without_serial: Mapped[int | None] = mapped_column(Integer)
    customers_ok: Mapped[int | None] = mapped_column(Integer)
    customers_gap: Mapped[int | None] = mapped_column(Integer)
    customers_routes: Mapped[int | None] = mapped_column(Integer)
    own_category: Mapped[int | None] = mapped_column(Integer)
    match_pct: Mapped[float | None] = mapped_column(Numeric(5, 2))
