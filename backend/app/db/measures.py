"""Counting an approved measure (ADR 0012). One selection of rows, `selection()`, gives the number,
its parts and the link to the grid, so a widget and the list behind it cannot differ."""

from dataclasses import replace
from datetime import date
from typing import Any, Literal, NotRequired, TypedDict

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dashboards.measures import DIMENSIONS, Measure
from app.db import kpi_lists, widgets
from app.db.kpi_lists import Scope
from app.db.models import DeviceResult, ReconRun
from app.db.results import NOT_IN_LISTING, DeviceFilter, count_devices


class Opens(TypedDict):
    """What the link behind the number lists: the web app adds the part that was clicked."""

    list: str | None
    filters: dict[str, str]
    blank: tuple[str, ...]
    count: int | None  # how many rows it lists; for match % those are the devices not matched


class Row(TypedDict):
    key: str | None
    label: str | None
    kind: Literal["value", "blank", "other"]
    count: int


class Data(TypedDict):
    value: float | None
    previous: float | None
    previous_reason: str | None
    better: str | None
    rows: list[Row]
    rows_not_shown: int
    parts_add_up: bool
    opens: Opens
    as_of: str
    note: NotRequired[dict[str, Any]]  # figures a definition needs, such as the silent days


class Month(TypedDict):
    """One month of a measure. No run_id: the month has no published run."""

    period: str
    run_id: int | None
    value: float | None
    count: int | None  # how many rows its link lists, as Opens.count


class MonthsRow(TypedDict):
    key: str | None
    label: str | None
    kind: Literal["value", "blank", "other"]
    counts: list[int | None]  # one for each month; None where the month has no value


class MonthsData(TypedDict):
    value: float | None  # the newest month's
    better: str | None
    months: list[Month]  # oldest first
    table: list[MonthsRow]
    rows_not_shown: int
    parts_add_up: bool
    opens: Opens  # for the newest month; another month's link has the same filters and its run


async def selection(db: AsyncSession, run: ReconRun, m: Measure) -> Scope | None:
    """The device rows a measure counts, before any filter. None: there is no earlier published
    month to compare with."""
    if m.list is not None:
        return await kpi_lists.device_scope(db, run, m.list)
    if m.fixed_outcome is not None:
        return Scope(run.id, (DeviceResult.outcome == m.fixed_outcome,))
    return Scope(run.id, ())


async def _count(db: AsyncSession, run: ReconRun, m: Measure, f: DeviceFilter) -> int | None:
    scope = await selection(db, run, m)
    return None if scope is None else await count_devices(db, scope.run_id, f, *scope.clauses)


async def values(
    db: AsyncSession, scope: Scope, f: DeviceFilter, split: str
) -> list[tuple[str, str, int]]:
    """(key, label, devices) for each value of a dimension. The key is what the grid's filter
    takes; only a customer's label differs from it. Devices with no value are left out."""
    d = DeviceResult
    where = (d.run_id == scope.run_id, *f.clauses(), *scope.clauses)
    if split in ("service", "business_line"):
        column = d.td_services if split == "service" else d.ax_entities
        each = select(d.id, func.unnest(column).label("key")).where(*where).subquery()
        rows = await db.execute(
            select(each.c.key, func.count(each.c.id.distinct())).group_by(each.c.key)
        )
        return [(k, k, n) for k, n in rows]
    if split == "customer":
        # From any of its devices in the run: an unexplained one has no AX line to name it.
        named = (
            select(d.customer_key, func.max(d.ax_billing_customer_name).label("name"))
            .where(d.run_id == scope.run_id, d.customer_from_ax)
            .group_by(d.customer_key)
            .subquery()
        )
        counted = (
            select(d.customer_key, func.count().label("n"))
            .where(*where)
            .group_by(d.customer_key)
            .subquery()
        )
        found = await db.execute(
            select(counted.c.customer_key, named.c.name, counted.c.n).outerjoin(
                named, named.c.customer_key == counted.c.customer_key
            )
        )
        return [(k, (name or "").strip() or k, n) for k, name, n in found]
    key: Any = {
        "company": d.td_company,
        "product": d.product_info,
        "region": d.td_region,
        "unit_status": func.coalesce(d.unit_status, NOT_IN_LISTING),
        "outcome": d.outcome,
    }[split]
    rows = await db.execute(select(key, func.count()).where(*where).group_by(key))
    return [(k, k, n) for k, n in rows if k is not None]


def _sort(found: list[tuple[str, str, int]], sort: str) -> None:
    if sort == "label":
        found.sort(key=lambda r: (r[1], r[0]))
    else:
        found.sort(key=lambda r: (r[2] if sort == "value_asc" else -r[2], r[1], r[0]))


async def _split(
    db: AsyncSession, scope: Scope, f: DeviceFilter, split: str, sort: str, limit: int, total: int
) -> tuple[list[Row], int]:
    """The parts, the largest `limit` of them as asked, then the devices with no value and, where
    the parts add up, the rest as one row. Also how many values are not shown."""
    found = await values(db, scope, f, split)
    _sort(found, sort)
    shown, hidden = found[:limit], len(found[limit:])
    rows = [Row(key=k, label=label, kind="value", count=n) for k, label, n in shown]
    blank = 0
    if DIMENSIONS[split].can_be_blank:
        none = replace(f, blank=(*f.blank, split))
        blank = await count_devices(db, scope.run_id, none, *scope.clauses)
        if blank:
            rows.append(Row(key=None, label=None, kind="blank", count=blank))
    if hidden and not DIMENSIONS[split].several:
        rest = total - blank - sum(n for _, _, n in shown)
        rows.append(Row(key=None, label=None, kind="other", count=rest))
    return rows, hidden


def _opens(m: Measure, f: DeviceFilter) -> Opens:
    given = {k: getattr(f, k) for k in DIMENSIONS if getattr(f, k) is not None}
    if m.fixed_outcome and m.list is None:
        given["outcome"] = m.fixed_outcome
    return Opens(list=m.list, filters=given, blank=tuple(f.blank), count=None)


async def _months(db: AsyncSession, run: ReconRun, n: int) -> list[tuple[str, ReconRun | None]]:
    """The n months up to the run's: the run itself and each earlier month's published run, from
    the first month that has one. A month between them without a run has None."""

    def back(k: int) -> date:
        year, month = divmod(run.period.year * 12 + run.period.month - 1 - k, 12)
        return date(year, month + 1, 1)

    published = await db.scalars(
        select(ReconRun).where(
            ReconRun.status == "published",
            ReconRun.period >= back(n - 1),
            ReconRun.period < run.period,
        )
    )
    runs = {r.period: r for r in published} | {run.period: run}
    periods = [p for p in map(back, reversed(range(n))) if p >= min(runs)]
    return [(p.strftime("%Y-%m"), runs.get(p)) for p in periods]


async def over_months(
    db: AsyncSession,
    run: ReconRun,
    m: Measure,
    f: DeviceFilter,
    split: str | None,
    sort: str,
    limit: int,
    n: int,
    today: date,
) -> MonthsData:
    """A measure for each of n months, and its parts. Every month is counted from its own run as
    data() counts one, so it equals that month's widget and the list its link opens. There is no
    total of the months: the same device is in several."""
    months: list[Month] = []
    scopes: list[Scope | None] = []
    for period, r in await _months(db, run, n):
        value: float | None = None
        count: int | None = None
        scope: Scope | None = None
        if r is not None and m.family == "ratio":
            got = await kpi_lists.number(db, r, m.key, f, today)
            value, count = got["value"], got["unmatched"]
        elif r is not None:
            scope = await selection(db, r, m)
            if scope is not None:
                value = count = await count_devices(db, scope.run_id, f, *scope.clauses)
        months.append(
            Month(period=period, run_id=None if r is None else r.id, value=value, count=count)
        )
        scopes.append(scope)
    opens = _opens(m, f)
    opens["count"] = months[-1]["count"]
    out = MonthsData(
        value=months[-1]["value"],
        better=m.better,
        months=months,
        table=[],
        rows_not_shown=0,
        parts_add_up=split is None or not DIMENSIONS[split].several,
        opens=opens,
    )
    if split is not None:
        totals = [month["count"] for month in months]
        out["table"], out["rows_not_shown"] = await _table(
            db, scopes, totals, f, split, sort, limit
        )
    return out


async def _table(
    db: AsyncSession,
    scopes: list[Scope | None],
    totals: list[int | None],
    f: DeviceFilter,
    split: str,
    sort: str,
    limit: int,
) -> tuple[list[MonthsRow], int]:
    """The parts of each month. The newest month chooses and orders the rows, as in its own
    widget; values that only older months have come after them."""
    order: list[tuple[str, str]] = []
    seen: set[str] = set()
    each: list[dict[str, int] | None] = [None] * len(scopes)
    for i in reversed(range(len(scopes))):
        scope = scopes[i]
        if scope is None:
            continue
        found = await values(db, scope, f, split)
        _sort(found, sort)
        each[i] = {k: n for k, _, n in found}
        order += [(k, label) for k, label, _ in found if k not in seen]
        seen |= {k for k, _, _ in found}
    shown, hidden = order[:limit], len(order[limit:])
    rows = [
        MonthsRow(
            key=k,
            label=label,
            kind="value",
            counts=[None if parts is None else parts.get(k, 0) for parts in each],
        )
        for k, label in shown
    ]
    blank: list[int | None] = [None if parts is None else 0 for parts in each]
    if DIMENSIONS[split].can_be_blank:
        none = replace(f, blank=(*f.blank, split))
        for i, scope in enumerate(scopes):
            if scope is not None:
                blank[i] = await count_devices(db, scope.run_id, none, *scope.clauses)
        if any(blank):
            rows.append(MonthsRow(key=None, label=None, kind="blank", counts=blank))
    if hidden and not DIMENSIONS[split].several:
        # With parts that add up, what is not shown is the total less the rows above it.
        rest = [
            None if total is None else total - sum(row["counts"][i] or 0 for row in rows)
            for i, total in enumerate(totals)
        ]
        rows.append(MonthsRow(key=None, label=None, kind="other", counts=rest))
    return rows, hidden


async def data(
    db: AsyncSession,
    run: ReconRun,
    m: Measure,
    f: DeviceFilter,
    split: str | None,
    sort: str,
    limit: int,
    today: date,
) -> Data:
    """A measure's number, last month's, its parts and the rows behind it."""
    out = Data(
        value=None,
        previous=None,
        previous_reason=None,
        better=m.better,
        rows=[],
        rows_not_shown=0,
        parts_add_up=split is None or not DIMENSIONS[split].several,
        opens=_opens(m, f),
        as_of=m.as_of,
    )
    before = await kpi_lists.previous_published(db, run)
    if m.family == "device":
        value = await _count(db, run, m, f)
        out["value"] = out["opens"]["count"] = value
        out["previous"] = None if before is None else await _count(db, before, m, f)
        if m.key == "silent_unexplained":
            out["note"] = {"days": await kpi_lists.silent_days(db)}
        scope = await selection(db, run, m)
        if split is not None and scope is not None and value is not None:
            rows, hidden = await _split(db, scope, f, split, sort, limit, value)
            out["rows"], out["rows_not_shown"] = rows, hidden
    elif m.key == "active_not_billed":
        n = (await widgets.kpi(db, run.id, m.key, f)).value
        out["value"] = out["opens"]["count"] = n
        if before is not None:
            out["previous"] = (await widgets.kpi(db, before.id, m.key, f)).value
    else:
        got = await kpi_lists.team_kpi(db, run, m.key, f, today)
        out["value"], out["previous"] = got["value"], got["previous"]
        out["opens"]["count"] = got.get("unmatched", got["value"])
    if m.as_of == "today":
        out["previous_reason"] = "as_of_today"
    elif out["previous"] is None:
        out["previous_reason"] = "no_earlier_month"
    return out
