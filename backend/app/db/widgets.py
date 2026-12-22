"""Queries behind the dashboard widgets (plan 6.6, phase-6 spec).

Device counts go through app.db.results.DeviceFilter, the device grid's own filter, so a widget's
number always equals the grid's with the same filters. Counts only: no euro fields (ADR 0001).
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ActiveUnitFinding, DeviceResult, ImportBatch, ImportIssue, ReconRun
from app.db.results import DeviceFilter, count_devices

MATCHED = ("matched_id", "matched_vehicle")
SOURCES = ("invoice_3dt", "ax", "unit_listing")


@dataclass(frozen=True, slots=True)
class Kpi:
    value: int
    percent: float | None = None


async def kpi(db: AsyncSession, run_id: int, name: str, f: DeviceFilter) -> Kpi:
    """One KPI card's number. 'matched' adds the Phase 4 match %: (matched_id + matched_vehicle
    on the 3DT side) / 3DT devices x 100, two decimals."""
    d = DeviceResult
    if name == "devices":
        return Kpi(await count_devices(db, run_id, f))
    if name == "td_devices":
        return Kpi(await count_devices(db, run_id, f, d.on_invoice.is_(True)))
    if name == "matched":
        matched = await count_devices(db, run_id, f, d.on_invoice.is_(True), d.outcome.in_(MATCHED))
        td = await count_devices(db, run_id, f, d.on_invoice.is_(True))
        return Kpi(matched, round(matched / td * 100, 2) if td else None)
    if name == "active_not_billed":
        n = await db.scalar(
            select(func.count()).where(
                ActiveUnitFinding.run_id == run_id,
                ActiveUnitFinding.finding == "not_invoiced_anywhere",
            )
        )
        return Kpi(int(n or 0))
    return Kpi(await count_devices(db, run_id, f, d.outcome == name))


async def outcome_segments(db: AsyncSession, run_id: int, f: DeviceFilter) -> dict[str, int]:
    """3DT-side devices by outcome: where the invoice lands."""
    d = DeviceResult
    rows = await db.execute(
        select(d.outcome, func.count())
        .where(d.run_id == run_id, d.on_invoice, *f.clauses())
        .group_by(d.outcome)
        .order_by(d.outcome)
    )
    return {outcome: int(n) for outcome, n in rows}


@dataclass(frozen=True, slots=True)
class CustomerGap:
    customer_key: str
    name: str | None
    td_devices: int
    ax_devices: int
    gap: int  # unexplained - ax_only, as recon.customer_result.gap


async def customer_gaps(
    db: AsyncSession, run_id: int, f: DeviceFilter, n: int
) -> list[CustomerGap]:
    """The n customers with the largest gap (either sign) among the filtered devices."""
    d = DeviceResult
    unexplained = func.count().filter(d.outcome == "unexplained")
    ax_only = func.count().filter(d.outcome == "ax_only")
    gap = unexplained - ax_only
    rows = await db.execute(
        select(
            d.customer_key,
            func.max(d.ax_billing_customer_name),
            func.count().filter(d.on_invoice.is_(True)),
            func.count().filter(d.on_ax),
            gap,
        )
        .where(d.run_id == run_id, *f.clauses())
        .group_by(d.customer_key)
        .order_by(func.abs(gap).desc(), d.customer_key)
        .limit(n)
    )
    return [CustomerGap(k, name, int(td), int(ax), int(g)) for k, name, td, ax, g in rows]


async def previous_published(db: AsyncSession, run: ReconRun) -> ReconRun | None:
    """The published run of the latest month before this run's month."""
    found: ReconRun | None = await db.scalar(
        select(ReconRun)
        .where(ReconRun.status == "published", ReconRun.period < run.period)
        .order_by(ReconRun.period.desc())
        .limit(1)
    )
    return found


@dataclass(frozen=True, slots=True)
class SourceStatus:
    source_type: str
    ready: int
    needs_review: int
    warnings: int  # warning issues on the ready files


@dataclass(frozen=True, slots=True)
class ImportStatus:
    sources: list[SourceStatus]
    finished_at: datetime | None
    published_at: datetime | None


async def import_status(db: AsyncSession, run: ReconRun) -> ImportStatus:
    b = ImportBatch
    counts = await db.execute(
        select(b.source_type, b.status, func.count())
        .where(b.period == run.period, b.status.in_(("ready", "needs_review")))
        .group_by(b.source_type, b.status)
    )
    by: dict[tuple[str | None, str], int] = {(s, st): int(n) for s, st, n in counts}
    warnings = await db.execute(
        select(b.source_type, func.count())
        .join(ImportIssue, ImportIssue.batch_id == b.id)
        .where(b.period == run.period, b.status == "ready", ImportIssue.severity == "warning")
        .group_by(b.source_type)
    )
    warned = {s: int(n) for s, n in warnings}
    return ImportStatus(
        [
            SourceStatus(
                s, by.get((s, "ready"), 0), by.get((s, "needs_review"), 0), warned.get(s, 0)
            )
            for s in SOURCES
        ],
        run.finished_at,
        run.published_at,
    )
