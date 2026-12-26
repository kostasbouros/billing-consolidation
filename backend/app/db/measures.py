"""Counting an approved measure (ADR 0012). One selection of rows, `selection()`, gives the number,
its parts and the link to the grid, so a widget and the list behind it cannot differ."""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, Literal, NotRequired, TypedDict

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dashboards.fields import FIELDS
from app.dashboards.measures import DIMENSIONS, SPLITS, Measure
from app.dashboards.periods import Change, Column, columns, earliest
from app.db import connections, fields, kpi_lists, widgets
from app.db.kpi_lists import Scope
from app.db.models import DeviceResult, Distributor, ReconRun, RuleCategory
from app.db.results import NOT_IN_LISTING, DeviceFilter, count_devices
from app.recon.rules import fold

Language = Literal["el", "en"]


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
    """One month of a measure, or one year as its last loaded month. No value: nothing is loaded
    for it. No change: nothing to compare with. No percent: also when the earlier value is 0."""

    period: str | None
    year: int | None
    run_id: int | None
    value: float | None
    count: int | None  # how many rows its link lists, as Opens.count
    compared_with: str | None
    change: float | None
    percent: float | None


class MonthsRow(TypedDict):
    """One figure for each of the months; None where the month has no value."""

    key: str | None
    label: str | None
    kind: Literal["value", "blank", "other"]
    counts: list[int | None]
    changes: list[float | None]
    percents: list[float | None]


class MonthsData(TypedDict):
    value: float | None  # of the month on screen
    better: str | None
    months: list[Month]  # the months, then the years, each oldest first
    table: list[MonthsRow]
    rows_not_shown: int
    parts_add_up: bool
    opens: Opens  # for the month on screen; another's link has the same filters and its run


@dataclass(slots=True)
class Counted:
    """A measure in one month. count: the rows behind the value, None if there is no list."""

    run_id: int | None = None
    value: float | None = None
    count: int | None = None
    parts: list[tuple[str, str, int]] = field(default_factory=list)  # key, label, count
    blank: int = 0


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
    db: AsyncSession, scope: Scope, f: DeviceFilter, split: str, language: Language = "en"
) -> list[tuple[str, str, int]]:
    """(key, label, devices) for each value of a dimension. The key is what the grid's filter
    takes; only the label of a customer, a category or a distributor differs from it. Devices with
    no value are left out."""
    d = DeviceResult
    where = (d.run_id == scope.run_id, *await f.clauses(db, scope.run_id), *scope.clauses)
    if split in FIELDS:
        await fields.ready(db)
        of = fields.lines(await db.get_one(ReconRun, scope.run_id), FIELDS[split]).c
        one = select(d.id, of.value).join_from(d, of.value.table, of.device_key == d.device_key)
        each = one.where(*where, of.value.is_not(None)).distinct().subquery()
        rows = await db.execute(select(each.c.value, func.count()).group_by(each.c.value))
        return [(k, k, n) for k, n in rows]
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
    if split == "category":
        # In the language asked for, which orders them; the web app shows its own name, by the key.
        name_in = RuleCategory.name_el if language == "el" else RuleCategory.name_en
        named_rows = await db.execute(
            select(RuleCategory.key, name_in, func.count())
            .select_from(d)
            .join(RuleCategory, RuleCategory.id == d.category_id)
            .where(*where)
            .group_by(RuleCategory.id)
        )
        return [(k, name, n) for k, name, n in named_rows]
    if split == "distributor":
        of_each = await db.execute(
            select(Distributor.id, Distributor.name, func.count())
            .select_from(d)
            .join(Distributor, Distributor.id == d.distributor_id)
            .where(*where)
            .group_by(Distributor.id)
        )
        return [(str(k), name, n) for k, name, n in of_each]
    key: Any = {
        "company": d.td_company,
        "product": d.product_info,
        "region": d.td_region,
        "unit_status": func.coalesce(d.unit_status, NOT_IN_LISTING),
        "outcome": d.outcome,
    }[split]
    rows = await db.execute(select(key, func.count()).where(*where).group_by(key))
    return [(k, k, n) for k, n in rows if k is not None]


def _sort(found: list[tuple[str, str, int]], sort: str, split: str) -> None:
    def name(label: str) -> str:  # one that users wrote is read without accents or capitals
        return fold(label) if split in ("category", "distributor") else label

    if sort in ("label", "label_desc"):
        found.sort(key=lambda r: (name(r[1]), r[0]), reverse=sort == "label_desc")
    else:
        found.sort(key=lambda r: (r[2] if sort == "value_asc" else -r[2], name(r[1]), r[0]))


async def _split(
    db: AsyncSession,
    scope: Scope,
    f: DeviceFilter,
    split: str,
    sort: str,
    limit: int,
    total: int,
    language: Language,
) -> tuple[list[Row], int]:
    """The parts, the largest `limit` of them as asked, then the devices with no value and, where
    the parts add up, the rest as one row. Also how many values are not shown."""
    found = await values(db, scope, f, split, language)
    _sort(found, sort, split)
    shown, hidden = found[:limit], len(found[limit:])
    rows = [Row(key=k, label=label, kind="value", count=n) for k, label, n in shown]
    blank = 0
    if SPLITS[split].can_be_blank:
        none = replace(f, blank=(*f.blank, split))
        blank = await count_devices(db, scope.run_id, none, *scope.clauses)
        if blank:
            rows.append(Row(key=None, label=None, kind="blank", count=blank))
    if hidden and not SPLITS[split].several:
        rest = total - blank - sum(n for _, _, n in shown)
        rows.append(Row(key=None, label=None, kind="other", count=rest))
    return rows, hidden


def _opens(m: Measure, f: DeviceFilter) -> Opens:
    given = {k: getattr(f, k) for k in DIMENSIONS if getattr(f, k) is not None} | dict(f.fields)
    if m.fixed_outcome and m.list is None:
        given["outcome"] = m.fixed_outcome
    return Opens(list=m.list, filters=given, blank=tuple(f.blank), count=None)


async def choices(
    db: AsyncSession, run: ReconRun, m: Measure | None, key: str
) -> tuple[list[tuple[str, str, int]], int]:
    """The values a filter can take, (key, label, count) of each, and how many have none: of the
    run's devices, or for a measure counted from the agreements files, of its connections or
    subscriptions."""
    if m is not None and m.family == "agreement":
        found = await _in_files(db, {run.period: list(run.ax_batch_ids)}, m, DeviceFilter(), key)
        return found[run.period].parts, found[run.period].blank
    blank = 0
    if SPLITS[key].can_be_blank:
        blank = await count_devices(db, run.id, DeviceFilter(blank=(key,)))
    return await values(db, Scope(run.id, ()), DeviceFilter(), key), blank


async def _runs(db: AsyncSession, run: ReconRun, first: date) -> dict[date, ReconRun]:
    """The run itself and the published run of each earlier month from `first`."""
    published = await db.scalars(
        select(ReconRun).where(
            ReconRun.status == "published",
            ReconRun.period >= first,
            ReconRun.period < run.period,
        )
    )
    return {r.period: r for r in published} | {run.period: run}


async def _in_run(
    db: AsyncSession,
    run: ReconRun,
    m: Measure,
    f: DeviceFilter,
    split: str | None,
    today: date,
    language: Language,
) -> Counted:
    """Counted as data() counts one month, so it equals that month's widget and its list."""
    out = Counted(run_id=run.id)
    if m.family == "ratio":
        got = await kpi_lists.number(db, run, m.key, f, today)
        out.value, out.count = got["value"], got["unmatched"]
        return out
    scope = await selection(db, run, m)
    if scope is None:
        return out
    out.value = out.count = await count_devices(db, scope.run_id, f, *scope.clauses)
    if split is not None:
        out.parts = await values(db, scope, f, split, language)
        if SPLITS[split].can_be_blank:
            none = replace(f, blank=(*f.blank, split))
            out.blank = await count_devices(db, scope.run_id, none, *scope.clauses)
    return out


async def _in_files(
    db: AsyncSession, files: dict[date, list[int]], m: Measure, f: DeviceFilter, split: str | None
) -> dict[date, Counted]:
    """Connections or subscriptions of each month, from its agreements files."""
    unit: Any = m.unit
    counted = await connections.count_months(db, files, unit, split, f)
    return {
        period: Counted(
            value=c.total,
            parts=[p for p in c.parts if p[0]] if split else [],
            blank=sum(n for key, _, n in c.parts if not key) if split else 0,
        )
        for period, c in counted.items()
    }


def _growth(now: float | None, then: float | None, m: Measure) -> tuple[float | None, float | None]:
    """The change in value and in %. Match % changes in points only, and nothing grows from 0."""
    if now is None or then is None:
        return None, None
    change = round(now - then, 2)
    if m.unit == "percent" or not then:
        return change, None
    return change, round(change / then * 100, 1) + 0.0  # + 0.0: no "-0.0"


def _table(
    m: Measure,
    cols: list[Column],
    counted: dict[date, Counted],
    split: str,
    sort: str,
    limit: int,
) -> tuple[list[MonthsRow], int]:
    """The parts of each column. The newest month chooses and orders the rows, as in its own
    widget; values that only older months have come after them. A value that is only in a month
    compared with has a row too: it is a loss."""
    order: list[tuple[str, str]] = []
    each: dict[date, dict[str, int]] = {}
    for period in sorted(counted, reverse=True):
        found = list(counted[period].parts)
        _sort(found, sort, split)
        order += [(k, label) for k, label, _ in found if all(k not in e for e in each.values())]
        each[period] = {k: n for k, _, n in found}
    if sort in ("change_desc", "change_asc"):
        main = next((c for c in reversed(cols) if c.year is None), cols[-1])

        def grown(key: str) -> int:
            if main.period is None or main.base is None:
                return 0
            return each[main.period].get(key, 0) - each[main.base].get(key, 0)

        order.sort(key=lambda r: grown(r[0]) if sort == "change_asc" else -grown(r[0]))

    def row(
        key: str | None, label: str | None, kind: Any, count: Callable[[date], int]
    ) -> MonthsRow:
        def at(period: date | None) -> int | None:
            known = period in counted and counted[period].value is not None
            return count(period) if period is not None and known else None

        grown = [_growth(at(c.period), at(c.base), m) for c in cols]
        return MonthsRow(
            key=key,
            label=label,
            kind=kind,
            counts=[at(c.period) for c in cols],
            changes=[change for change, _ in grown],
            percents=[percent for _, percent in grown],
        )

    def part(key: str) -> Callable[[date], int]:
        return lambda period: each[period].get(key, 0)

    shown, hidden = order[:limit], len(order[limit:])
    rows = [row(k, label, "value", part(k)) for k, label in shown]
    if any(c.blank for c in counted.values()):
        rows.append(row(None, None, "blank", lambda p: counted[p].blank))
    if hidden and m.adds_up(split):
        # With parts that add up, what is not shown is the total less the rows above it.
        def rest(p: date) -> int:
            return (
                int(counted[p].value or 0)
                - counted[p].blank
                - sum(each[p].get(k, 0) for k, _ in shown)
            )

        rows.append(row(None, None, "other", rest))
    return rows, hidden


async def over_months(
    db: AsyncSession,
    run: ReconRun,
    m: Measure,
    f: DeviceFilter,
    split: str | None,
    sort: str,
    limit: int,
    months: int | None,
    today: date,
    years: int | None = None,
    change: Change | None = None,
    language: Language = "en",
) -> MonthsData:
    """A measure for each month and year asked for, its parts, and the change of each (ADR 0012
    and 0014). There is no total of the months: the same device is in several."""
    first = earliest(run.period, months, years, change)
    loaded: dict[date, Any] = (
        await connections.files(db, run, first)
        if m.family == "agreement"
        else await _runs(db, run, first)
    )
    cols = columns(run.period, loaded, months, years, change)
    needed = {p for c in cols for p in (c.period, c.base) if p in loaded}
    if m.family == "agreement":
        counted = await _in_files(db, {p: loaded[p] for p in needed if p}, m, f, split)
    else:
        counted = {
            p: await _in_run(db, loaded[p], m, f, split, today, language) for p in needed if p
        }

    def month(c: Column) -> Month:
        now = counted.get(c.period, Counted()) if c.period else Counted()
        then = counted.get(c.base, Counted()) if c.base else Counted()
        grown, percent = _growth(now.value, then.value, m)
        return Month(
            period=None if c.period is None else c.period.strftime("%Y-%m"),
            year=c.year,
            run_id=now.run_id,
            value=now.value,
            count=now.count,
            compared_with=None if c.base is None else c.base.strftime("%Y-%m"),
            change=grown,
            percent=percent,
        )

    on_screen = counted.get(run.period, Counted())
    opens = _opens(m, f)
    opens["count"] = on_screen.count
    rows, hidden = ([], 0) if split is None else _table(m, cols, counted, split, sort, limit)
    return MonthsData(
        value=on_screen.value,
        better=m.better,
        months=[month(c) for c in cols],
        table=rows,
        rows_not_shown=hidden,
        parts_add_up=m.adds_up(split),
        opens=opens,
    )


async def _from_files(
    db: AsyncSession,
    run: ReconRun,
    m: Measure,
    f: DeviceFilter,
    split: str | None,
    sort: str,
    limit: int,
    today: date,
    out: Data,
) -> Data:
    """Connections or subscriptions of the month on screen, and of the month before."""
    got = await over_months(db, run, m, f, split, sort, limit, None, today, change="previous")
    (now,) = got["months"]
    out["value"] = now["value"]
    if now["value"] is not None and now["change"] is not None:
        out["previous"] = now["value"] - now["change"]
    out["rows"] = [
        Row(key=r["key"], label=r["label"], kind=r["kind"], count=r["counts"][0] or 0)
        for r in got["table"]
        if r["counts"][0]
    ]
    out["rows_not_shown"] = got["rows_not_shown"]
    return out


async def data(
    db: AsyncSession,
    run: ReconRun,
    m: Measure,
    f: DeviceFilter,
    split: str | None,
    sort: str,
    limit: int,
    today: date,
    language: Language = "en",
) -> Data:
    """A measure's number, last month's, its parts and the rows behind it."""
    out = Data(
        value=None,
        previous=None,
        previous_reason=None,
        better=m.better,
        rows=[],
        rows_not_shown=0,
        parts_add_up=m.adds_up(split),
        opens=_opens(m, f),
        as_of=m.as_of,
    )
    if m.family == "agreement":
        out = await _from_files(db, run, m, f, split, sort, limit, today, out)
        if out["previous"] is None:
            out["previous_reason"] = "no_earlier_month"
        return out
    before = await kpi_lists.previous_published(db, run)
    if m.family == "device":
        value = await _count(db, run, m, f)
        out["value"] = out["opens"]["count"] = value
        out["previous"] = None if before is None else await _count(db, before, m, f)
        if m.key == "silent_unexplained":
            out["note"] = {"days": await kpi_lists.silent_days(db)}
        scope = await selection(db, run, m)
        if split is not None and scope is not None and value is not None:
            rows, hidden = await _split(db, scope, f, split, sort, limit, value, language)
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
