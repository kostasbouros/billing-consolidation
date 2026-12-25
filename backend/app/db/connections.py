"""Connections and subscriptions from the AX agreement lines (owner's definitions, 2026-12-24).

A connection is a unique Job Number, a subscription is one line. Every line counts, charged or not
and ended or not. B2C is the products in B2C_PRODUCTS, B2B is all the others. Counts only: no euro
fields (ADR 0001).
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from sqlalchemy import (
    ColumnElement,
    Date,
    Subquery,
    Text,
    and_,
    cast,
    column,
    func,
    literal,
    or_,
    select,
    union_all,
    values,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.dashboards.fields import FIELDS
from app.db import fields
from app.db.models import AxAgreementLine, DeviceResult, ImportBatch, ReconRun
from app.db.results import DeviceFilter

B2C_PRODUCTS = ("WITH U CAR", "WITH U MOTO")


def product_name(column: Any) -> ColumnElement[str]:
    return func.btrim(func.regexp_replace(func.coalesce(column, ""), r"\s+", " ", "g"))


def product_key(column: Any) -> ColumnElement[str]:
    """One key per product: the two systems differ in case and spaces. Blank: ''."""
    return func.upper(product_name(column))


def _job() -> ColumnElement[str | None]:
    return func.nullif(func.btrim(AxAgreementLine.job_number), "")


def _kept(*month: Any) -> ColumnElement[bool]:
    """A line that is in two files of a month counts once, from the newest, as in
    app.db.engine_inputs; a line without its key always counts."""
    a = AxAgreementLine
    nth = func.row_number().over(
        partition_by=(*month, a.agreement, a.line_no), order_by=(a.batch_id.desc(), a.id)
    )
    return or_(a.agreement.is_(None), a.line_no.is_(None), nth == 1)


def _lines(batch_ids: list[int]) -> Subquery:
    """The lines of each month."""
    a = AxAgreementLine
    b = ImportBatch
    rows = (
        select(
            b.period,
            product_key(a.product).label("product"),
            product_name(a.product).label("name"),
            _job().label("job"),
            a.ax_entity,
            _kept(b.period).label("kept"),
        )
        .join(b, a.batch_id == b.id)
        .where(a.batch_id.in_(batch_ids))
        .subquery()
    )
    return select(rows).where(rows.c.kept).subquery()


@dataclass(frozen=True, slots=True)
class ProductRow:
    product: str | None  # None: no product
    td: int
    ax: int
    subscriptions: int
    subscriptions_49: int
    subscriptions_41: int


async def by_product(db: AsyncSession, run: ReconRun) -> tuple[list[ProductRow], ProductRow]:
    """One row per product of either system, by name, those without one last; and the total."""
    # A product is shown in its most common spelling (mode).
    lines = _lines(run.ax_batch_ids)
    c = lines.c
    counts = (
        func.count(c.job.distinct()),
        func.count(),
        func.count().filter(c.ax_entity == "49"),
        func.count().filter(c.ax_entity == "41"),
    )
    ax = {
        key: (name, numbers)
        for key, name, *numbers in await db.execute(
            select(c.product, func.mode().within_group(c.name), *counts).group_by(c.product)
        )
    }
    d = DeviceResult
    key = product_key(d.product_info)
    td = {
        k: (name, int(n))
        for k, name, n in await db.execute(
            select(key, func.mode().within_group(product_name(d.product_info)), func.count())
            .where(d.run_id == run.id, d.on_invoice.is_(True))
            .group_by(key)
        )
    }
    rows = []
    for k in sorted(ax.keys() | td.keys(), key=lambda k: (k == "", k)):
        ax_name, numbers = ax.get(k, (None, [0, 0, 0, 0]))
        td_name, devices = td.get(k, (None, 0))
        rows.append(ProductRow(ax_name or td_name or None, devices, *map(int, numbers)))
    all_lines = (await db.execute(select(*counts).select_from(lines))).one()
    # Its connections are counted, not added up: a job on two products is still one connection.
    return rows, ProductRow(None, sum(r.td for r in rows), *map(int, all_lines))


@dataclass(frozen=True, slots=True)
class MonthRow:
    """None: that month, or the one before it, has no agreements file."""

    period: date
    opening: int | None
    new: int | None
    disconnected: int | None
    closing: int | None
    churn: float | None


@dataclass(frozen=True, slots=True)
class Year:
    """The months that could be compared; None when there are none."""

    new: int | None
    disconnected: int | None
    churn: float | None


def _percent(part: int, whole: int | None) -> float | None:
    return round(part / whole * 100, 2) if whole else None


async def _batches(db: AsyncSession, run: ReconRun, first: date) -> list[int]:
    """The AX files of each month from `first` to the run's: the run's own, another month's
    published run's, else its confirmed ones. So an earlier month needs its AX file only."""
    published = {
        period: ids
        for period, ids in await db.execute(
            select(ReconRun.period, ReconRun.ax_batch_ids).where(
                ReconRun.status == "published", ReconRun.period.between(first, run.period)
            )
        )
    }
    published[run.period] = run.ax_batch_ids
    b = ImportBatch
    ready = await db.scalars(
        select(b.id).where(
            b.source_type == "ax",
            b.status == "ready",
            b.period.between(first, run.period),
            b.period.not_in(list(published)),
        )
    )
    return [*ready, *(i for ids in published.values() for i in ids)]


async def by_month(db: AsyncSession, run: ReconRun, *, b2c: bool) -> tuple[list[MonthRow], Year]:
    """January to the run's month. Opening is the month before's closing, so the year needs the
    December before it to compare January."""
    year, last = run.period.year, run.period.month
    first = date(year - 1, 12, 1)
    batch_ids = await _batches(db, run, first)
    loaded = set(await db.scalars(select(ImportBatch.period).where(ImportBatch.id.in_(batch_ids))))
    c = _lines(batch_ids).c
    is_b2c = c.product.in_(B2C_PRODUCTS)
    jobs = (
        select(c.period, c.job)
        .where(c.job.is_not(None), is_b2c if b2c else ~is_b2c)
        .distinct()
        .subquery()
    )
    seen = select(
        jobs.c.period,
        func.lag(jobs.c.period).over(partition_by=jobs.c.job, order_by=jobs.c.period).label("prev"),
    ).subquery()
    month_before = cast(seen.c.period - func.make_interval(0, 1), Date)
    counted = await db.execute(
        select(
            seen.c.period,
            func.count(),
            func.count().filter(and_(seen.c.prev.is_not(None), seen.c.prev == month_before)),
        ).group_by(seen.c.period)
    )
    by_period = {period: (int(n), int(stayed)) for period, n, stayed in counted}

    rows = []
    before = first
    for month in range(1, last + 1):
        period = date(year, month, 1)
        opening = by_period.get(before, (0, 0))[0] if before in loaded else None
        closing, stayed = by_period.get(period, (0, 0)) if period in loaded else (None, 0)
        if opening is None or closing is None:
            rows.append(MonthRow(period, opening, None, None, closing, None))
        else:
            gone = opening - stayed
            rows.append(
                MonthRow(period, opening, closing - stayed, gone, closing, _percent(gone, closing))
            )
        before = period
    compared = [r for r in rows if r.disconnected is not None]
    if not compared:
        return rows, Year(None, None, None)
    gone = sum(r.disconnected or 0 for r in compared)
    return rows, Year(sum(r.new or 0 for r in compared), gone, _percent(gone, compared[0].opening))


async def files(db: AsyncSession, run: ReconRun, first: date) -> dict[date, list[int]]:
    """The AX files of each month that has any, from `first` to the run's month."""
    out: dict[date, list[int]] = defaultdict(list)
    b = ImportBatch
    ids = await _batches(db, run, first)
    for period, id_ in await db.execute(select(b.period, b.id).where(b.id.in_(ids))):
        out[period].append(id_)
    return dict(out)


@dataclass(frozen=True, slots=True)
class MonthCount:
    total: int
    parts: list[tuple[str, str, int]]  # key, name, count; the key '' holds lines with no value


async def _products(
    db: AsyncSession, batch_ids: list[int]
) -> tuple[dict[str, str], dict[str, str]]:
    """Each spelling's key, and each key's most common spelling, as by_product shows it."""
    raw = func.coalesce(AxAgreementLine.product, "").label("raw")
    spelt = (
        select(raw, func.count().label("n"))
        .where(AxAgreementLine.batch_id.in_(batch_ids))
        .group_by(raw)
        .subquery()
    )
    keys, names = {}, {}
    rows = await db.execute(
        select(spelt.c.raw, product_key(spelt.c.raw), product_name(spelt.c.raw)).order_by(spelt.c.n)
    )
    for spelling, key, name in rows:
        keys[spelling] = key
        names[key] = name  # the last one is the most common
    return keys, names


async def _customers(db: AsyncSession, batch_ids: list[int]) -> dict[str, str]:
    """Each billing customer's name: the last in sort order, as for the devices."""
    a = AxAgreementLine
    code = func.btrim(a.billing_customer_code)
    rows = await db.execute(
        select(code, func.max(func.btrim(a.billing_customer_name)))
        .where(a.batch_id.in_(batch_ids), code != "")
        .group_by(code)
    )
    return {code: name for code, name in rows if name}


def _column(key: str) -> Any:
    """The value of a line for a split or a filter, '' if it has none."""
    a = AxAgreementLine
    if key == "business_line":
        return a.ax_entity
    if key == "customer":
        return func.btrim(func.coalesce(a.billing_customer_code, ""))
    if key == "product":  # each spelling; _products says which product it is
        return func.coalesce(a.product, "")
    return func.coalesce(fields.value(a, FIELDS[key]), "")


def _wanted(f: DeviceFilter, keys: dict[str, str]) -> list[ColumnElement[bool]]:
    """The lines a filter keeps. The keys are each spelling's product."""

    def spelt(product: str) -> list[str]:
        return [spelling for spelling, key in keys.items() if key == product]

    given = {"business_line": f.business_line, "customer": f.customer, **f.fields}
    out = [_column(k) == v for k, v in given.items() if v is not None]
    if f.product is not None:
        out.append(_column("product").in_(spelt(f.product)))
    for b in f.blank:
        out.append(_column(b).in_(spelt("")) if b == "product" else _column(b) == "")
    return out


async def count_months(
    db: AsyncSession,
    months: dict[date, list[int]],
    unit: Literal["connection", "subscription"],
    split: str | None,
    f: DeviceFilter,
) -> dict[date, MonthCount]:
    """The connections or subscriptions in the files of each month, and their parts.

    One month at a time: its 30,000 lines are grouped in the database's normal memory, where twelve
    months together spill to disk and take five times as long."""
    keys: dict[str, str] = {}
    names: dict[str, str] = {}
    all_files = [i for ids in months.values() for i in ids]
    if "product" in (split, *f.blank) or f.product is not None:
        keys, names = await _products(db, all_files)
    if split != "product":
        names = await _customers(db, all_files) if split == "customer" else {}
    out = {}
    for period, ids in months.items():
        total, parts = await _count(db, ids, unit, split, _wanted(f, keys), keys)
        out[period] = MonthCount(total, [(k, names.get(k, k), n) for k, n in parts])
    return out


async def _count(
    db: AsyncSession,
    batch_ids: list[int],
    unit: str,
    split: str | None,
    wanted: list[ColumnElement[bool]],
    keys: dict[str, str],
) -> tuple[int, list[tuple[str, int]]]:
    a = AxAgreementLine
    part: Any = literal("", Text) if split is None else _column(split)
    # A file has no repeated lines (app.imports), so only several files are searched for them.
    kept = _kept() if len(batch_ids) > 1 else literal(True)
    lines = (
        select(
            part.label("part"),
            _job().label("job"),
            kept.label("kept"),
            and_(literal(True), *wanted).label("wanted"),  # beside kept: an older line is no match
        )
        .where(a.batch_id.in_(batch_ids))
        .subquery()
    )
    where: list[ColumnElement[bool]] = [lines.c.kept, lines.c.wanted]
    key: Any = lines.c.part
    source: Any = lines
    if split == "product":
        tidy = values(column("raw", Text), column("key", Text), name="tidy").data(
            list(keys.items()) or [("", "")]
        )
        source, key = lines.join(tidy, tidy.c.raw == lines.c.part), tidy.c.key
    if unit == "subscription":
        rows = await db.execute(
            select(key, func.count()).select_from(source).where(*where).group_by(key)
        )
        counted = [(k, int(n)) for k, n in rows]
        return sum(n for _, n in counted), counted
    if split is None:
        distinct = select(lines.c.job).where(*where, lines.c.job.is_not(None)).distinct().subquery()
        return int(await db.scalar(select(func.count()).select_from(distinct)) or 0), []
    each = (
        select(key.label("key"), lines.c.job)
        .select_from(source)
        .where(*where, lines.c.job.is_not(None))
        .distinct()
        .cte("each")
        .prefix_with("MATERIALIZED")
    )
    # A job on two products is one connection, so the total is counted, not added up.
    jobs = select(each.c.job).distinct().subquery()
    rows = await db.execute(
        union_all(
            select(literal(None, Text), func.count()).select_from(jobs),
            select(each.c.key, func.count()).group_by(each.c.key),
        )
    )
    total, *counted = sorted(((k, int(n)) for k, n in rows), key=lambda r: r[0] is not None)
    return total[1], counted
