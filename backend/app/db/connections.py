"""Connections and subscriptions from the AX agreement lines (owner's definitions, 2026-12-24).

A connection is a unique Job Number, a subscription is one line. Every line counts, charged or not
and ended or not. B2C is the products in B2C_PRODUCTS, B2B is all the others. Counts only: no euro
fields (ADR 0001).
"""

from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, Date, Subquery, and_, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AxAgreementLine, DeviceResult, ImportBatch, ReconRun

B2C_PRODUCTS = ("WITH U CAR", "WITH U MOTO")


def product_name(column: Any) -> ColumnElement[str]:
    return func.btrim(func.regexp_replace(func.coalesce(column, ""), r"\s+", " ", "g"))


def product_key(column: Any) -> ColumnElement[str]:
    """One key per product: the two systems differ in case and spaces. Blank: ''."""
    return func.upper(product_name(column))


def _job() -> ColumnElement[str | None]:
    return func.nullif(func.btrim(AxAgreementLine.job_number), "")


def _lines(batch_ids: list[int]) -> Subquery:
    """The lines of each month. A line that is in two files of a month counts once, from the newest,
    as in app.db.engine_inputs; a line without its key always counts."""
    a = AxAgreementLine
    b = ImportBatch
    nth = func.row_number().over(
        partition_by=(b.period, a.agreement, a.line_no), order_by=(a.batch_id.desc(), a.id)
    )
    rows = (
        select(
            b.period,
            product_key(a.product).label("product"),
            product_name(a.product).label("name"),
            _job().label("job"),
            a.ax_entity,
            or_(a.agreement.is_(None), a.line_no.is_(None), nth == 1).label("kept"),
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
