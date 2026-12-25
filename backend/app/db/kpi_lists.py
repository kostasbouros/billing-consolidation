"""The team KPIs (ADR 0006, addendum of 2026-12-23) and the lists behind them.

A KPI's number and its list come from the same clauses, so a card always equals the rows it opens.
The month-to-month ones compare with the published run of the latest earlier month; without one
they have no value, which is not the same as zero.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import cases, results
from app.db.batches import setting
from app.db.models import (
    ActiveUnitFinding,
    BillingOverdueLine,
    CustomerResult,
    DeviceResult,
    ReconRun,
)
from app.db.results import COUNTED, IN_FIGURES, DeviceFilter, count_devices
from app.recon.kpis import GAP_FLAGS

MATCHED = ("matched_id", "matched_vehicle")
# KPIs of the dashboards' first set keep their own query (app.db.widgets.kpi).
TEAM_KPIS = (
    "match_pct",
    "new_unexplained",
    "stuck_unexplained",
    "silent_unexplained",
    "overdue_lines",
    "customers_gap",
    "open_cases",
    "probable_swaps",
)
BETTER = {
    "active_not_billed": "lower",
    **{k: "higher" if k == "match_pct" else "lower" for k in TEAM_KPIS},
}
# These count customers, AX lines, cases or listing units, so no device filter applies.
WITHOUT_FILTERS = {"active_not_billed", "overdue_lines", "customers_gap", "open_cases"}


async def previous_published(db: AsyncSession, run: ReconRun) -> ReconRun | None:
    """The published run of the latest month before this run's month."""
    found: ReconRun | None = await db.scalar(
        select(ReconRun)
        .where(ReconRun.status == "published", ReconRun.period < run.period)
        .order_by(ReconRun.period.desc())
        .limit(1)
    )
    return found


async def silent_days(db: AsyncSession) -> int:
    return int(await setting(db, "silent_unit_days") or 90)


@dataclass(frozen=True, slots=True)
class Scope:
    """Which device rows a list holds. A resolved device may be on no list of this month, so
    'resolved_unexplained' reads last month's rows, as they were then."""

    run_id: int
    clauses: tuple[ColumnElement[bool], ...]


async def device_scope(db: AsyncSession, run: ReconRun, name: str) -> Scope | None:
    """None: the list needs an earlier published month and there is none."""
    d = DeviceResult
    unexplained = d.outcome == "unexplained"
    if name == "in_figures":
        return Scope(run.id, (IN_FIGURES,))
    if name == "invoiced":
        return Scope(run.id, (COUNTED,))
    if name == "matched":
        return Scope(run.id, (COUNTED, d.outcome.in_(MATCHED)))
    if name == "unmatched":
        return Scope(run.id, (COUNTED, d.outcome.not_in(MATCHED)))
    if name == "probable_swaps":
        return Scope(run.id, (d.probable_swap.is_(True),))
    if name == "silent_unexplained":
        return Scope(run.id, (unexplained, d.last_data_days > await silent_days(db)))
    before = await previous_published(db, run)
    if before is None:
        return None
    if name == "new_unexplained":
        return Scope(run.id, (unexplained, d.device_key.not_in(_unexplained(before.id))))
    if name == "stuck_unexplained":
        # IS TRUE: Postgres then reads the earlier month's devices once into a hash. As a plain IN
        # it may compare every pair, seconds a month, until it has statistics on a new run's rows.
        both = d.device_key.in_(_unexplained(before.id)).is_(True)
        return Scope(run.id, (unexplained, both))
    if name == "resolved_unexplained":
        return Scope(before.id, (unexplained, d.device_key.not_in(_unexplained(run.id))))
    raise ValueError(f"no such device list: {name}")


def _unexplained(run_id: int) -> Any:
    return select(DeviceResult.device_key).where(
        DeviceResult.run_id == run_id, DeviceResult.outcome == "unexplained"
    )


async def list_devices(
    db: AsyncSession,
    run: ReconRun,
    name: str,
    f: DeviceFilter,
    *,
    after_id: int | None,
    limit: int | None,
) -> list[DeviceResult]:
    scope = await device_scope(db, run, name)
    if scope is None:
        return []
    return await results.devices(
        db, scope.run_id, f, after_id=after_id, limit=limit, extra=scope.clauses
    )


async def _count(db: AsyncSession, run: ReconRun, name: str, f: DeviceFilter) -> int | None:
    scope = await device_scope(db, run, name)
    return None if scope is None else await count_devices(db, scope.run_id, f, *scope.clauses)


async def _rows(db: AsyncSession, model: Any, *where: ColumnElement[bool]) -> int:
    return int(await db.scalar(select(func.count()).select_from(model).where(*where)) or 0)


async def number(
    db: AsyncSession, run: ReconRun, name: str, f: DeviceFilter, today: date
) -> dict[str, Any]:
    """A team KPI's number for one run, without the month before."""
    if name == "match_pct":
        td = await count_devices(db, run.id, f, COUNTED)
        unmatched = await _count(db, run, "unmatched", f) or 0
        return {
            "value": round((td - unmatched) / td * 100, 2) if td else None,
            "unmatched": unmatched,
        }
    if name == "new_unexplained":
        return {
            "value": await _count(db, run, name, f),
            "resolved": await _count(db, run, "resolved_unexplained", f),
        }
    if name == "silent_unexplained":
        return {"value": await _count(db, run, name, f), "days": await silent_days(db)}
    if name == "overdue_lines":
        line = BillingOverdueLine
        n = await _rows(db, line, line.run_id == run.id, line.kind == "overdue")
        return {"value": n}
    if name == "customers_gap":
        c = CustomerResult
        return {
            "value": await _rows(db, c, c.run_id == run.id, c.flag.in_(GAP_FLAGS)),
            "total": await _rows(db, c, c.run_id == run.id),
        }
    if name == "open_cases":
        live, overdue = await cases.live_counts(db, today)
        return {"value": live, "overdue": overdue}
    return {"value": await _count(db, run, name, f)}


async def team_kpi(
    db: AsyncSession, run: ReconRun, name: str, f: DeviceFilter, today: date
) -> dict[str, Any]:
    """The card's data. Cases are as they stand today, so they have no earlier month."""
    data = await number(db, run, name, f, today)
    before = None if name == "open_cases" else await previous_published(db, run)
    then = None if before is None else await number(db, before, name, f, today)
    return {**data, "previous": then and then["value"], "better": BETTER[name]}


async def other_rows(db: AsyncSession, run: ReconRun, name: str) -> Sequence[Any]:
    """The rows of a list that is not of devices, in the order the screen loads them."""
    if name == "customers_gap":
        return await results.customers(db, run.id, results.WITH_GAP, after_id=None, limit=None)
    if name == "overdue_lines":
        return await results.overdue(db, run.id, "overdue", after_id=None, limit=None)
    if name == "active_not_billed":
        finding = "not_invoiced_anywhere"
        rows: list[ActiveUnitFinding] = await results.active_findings(
            db, run.id, finding, after_id=None, limit=None
        )
        return rows
    raise ValueError(f"no such list: {name}")
