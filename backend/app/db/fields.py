"""The SQL of a column of the files that devices are split or filtered by (app.dashboards.fields).

A device has the values of its rows in the files of its run: its row in the unit listing, and every
line with its IMEI or SERIAL, charged or not and ended or not. As in app.db.engine_inputs, a line
that a newer file of the month also has is read from there, and of the units the newest listing's
first row counts.
"""

from typing import Any

from sqlalchemy import ColumnElement, Date, Subquery, and_, case, func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.dashboards.fields import FIELDS, Field
from app.db.models import (
    AxAgreementLine,
    DeviceResult,
    ReconRun,
    TdInvoiceLine,
    UnitSnapshotRow,
)

_NO_DATE_BEFORE = 1901  # AX writes 1900-01-01 for "no end"
_TO_CHAR = {"year": "YYYY", "quarter": 'YYYY-"Q"Q', "month": "YYYY-MM"}


async def ready(db: AsyncSession) -> None:
    """Call it before a query with `lines`, `is_value` or `is_blank`; it lasts for the transaction.
    Until Postgres has statistics on a new run and its files, it expects one row of them and then
    compares every device with every line, over 9 s a widget. So it may only join them by a hash."""
    await db.execute(select(func.set_config("enable_nestloop", "off", True)))


def value(line: Any, f: Field) -> ColumnElement[str | None]:
    """The column's value in words: text without the spaces around it, or "2026", "2026-Q4",
    "2026-11" of a date in Athens. NULL if it is empty."""
    column = getattr(line, f.column)
    if f.part is None:
        return func.nullif(func.btrim(column), "")
    if not isinstance(column.type, Date):
        column = func.timezone("Europe/Athens", column)
    known = func.date_part("year", column) >= _NO_DATE_BEFORE
    return case((known, func.to_char(column, _TO_CHAR[f.part])))


def _words(column: Any) -> ColumnElement[str]:
    return func.upper(func.regexp_replace(func.btrim(func.coalesce(column, "")), r"\s+", " ", "g"))


def lines(run: ReconRun, f: Field) -> Subquery:
    """(device_key, value) of the run's files; a device with several lines is there several times,
    and one whose value is empty has NULL."""
    if f.source == "unit":
        u = UnitSnapshotRow
        by_key = u.device_key.collate("C")  # the same rows, sorted quicker
        return (
            select(u.device_key, value(u, f).label("value"))
            .ext(distinct_on(by_key))
            .where(u.batch_id.in_(run.unit_batch_ids), u.device_key.is_not(None))
            .order_by(by_key, u.snapshot_at.desc(), u.batch_id.desc(), u.id)
            .subquery()
        )
    line: Any = AxAgreementLine if f.source == "ax" else TdInvoiceLine
    batch_ids = run.ax_batch_ids if f.source == "ax" else run.td_batch_ids
    newer = aliased(line)
    if f.source == "ax":
        same = and_(newer.agreement == line.agreement, newer.line_no == line.line_no)
    else:
        same = and_(
            newer.device_key == line.device_key,
            func.btrim(func.coalesce(newer.invoice, ""))
            == func.btrim(func.coalesce(line.invoice, "")),
            _words(newer.service_name) == _words(line.service_name),
        )
    rows = select(line.device_key, value(line, f).label("value")).where(
        line.batch_id.in_(batch_ids), line.device_key.is_not(None)
    )
    if len(batch_ids) > 1:
        in_newer = newer.batch_id.in_(batch_ids) & (newer.batch_id > line.batch_id) & same
        rows = rows.where(~select(newer.id).where(in_newer).exists())
    return rows.subquery()


def is_value(run: ReconRun, key: str, wanted: str) -> ColumnElement[bool]:
    """The devices with this value on at least one of their rows."""
    of = lines(run, FIELDS[key]).c
    return DeviceResult.device_key.in_(select(of.device_key).where(of.value == wanted))


def is_blank(run: ReconRun, key: str) -> ColumnElement[bool]:
    """The devices with no value: no row in that file, or an empty cell in all of them.
    NOT EXISTS, because Postgres compares every pair for a NOT IN this large."""
    of = lines(run, FIELDS[key]).c
    has_one = (of.device_key == DeviceResult.device_key) & of.value.is_not(None)
    return ~select(of.device_key).where(has_one).correlate(DeviceResult).exists()
