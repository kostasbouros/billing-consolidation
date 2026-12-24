"""Import preview (plan 5, step 6): what a batch holds, and how it differs from the same
source in the previous period. Counts only: no keys, names or plates leave this module."""

from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import Select, distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    AxAgreementLine,
    ImportBatch,
    ImportIssue,
    TdInvoiceLine,
    UnitSnapshotRow,
)

TOP_ISSUE_CODES = 10

# Line table and the column that names the company, per source.
_SOURCES: dict[str, tuple[Any, Any]] = {
    "invoice_3dt": (TdInvoiceLine, TdInvoiceLine.company),
    "ax": (AxAgreementLine, AxAgreementLine.billing_customer_code),
    "unit_listing": (UnitSnapshotRow, UnitSnapshotRow.company),
}


@dataclass(frozen=True)
class Previous:
    period: date
    batch_ids: list[int]
    new_devices: int
    removed_devices: int
    new_companies: int


@dataclass(frozen=True)
class Preview:
    rows_read: int
    rows_rejected: int
    unique_devices: int
    blank_key_rows: int
    rows_per_sheet: dict[str, int]
    issues_by_code: list[tuple[str, str, int]]  # severity, code, count
    previous: Previous | None


def _month_before(day: date) -> date:
    return date(day.year - 1, 12, 1) if day.month == 1 else date(day.year, day.month - 1, 1)


async def _count_except(db: AsyncSession, left: Select[Any], right: Select[Any]) -> int:
    count = await db.scalar(select(func.count()).select_from(left.except_(right).subquery()))
    return int(count or 0)


def _keys(model: Any, column: Any, batch_ids: list[int]) -> Select[Any]:
    return select(column).where(model.batch_id.in_(batch_ids), column.is_not(None)).distinct()


async def _previous(
    db: AsyncSession, batch: ImportBatch, model: Any, company: Any
) -> Previous | None:
    period = _month_before(batch.period)
    name = func.upper(func.trim(company))
    query = select(ImportBatch.id).where(
        ImportBatch.period == period,
        ImportBatch.source_type == batch.source_type,
        ImportBatch.status == "ready",
    )
    if batch.source_type == "invoice_3dt":
        # One invoice per reseller: compare with that reseller's, known by a company they share.
        mine = _keys(model, name, [batch.id])
        query = query.where(ImportBatch.id.in_(select(model.batch_id).where(name.in_(mine))))
    ids = list(await db.scalars(query.order_by(ImportBatch.id)))
    if not ids:
        return None
    return Previous(
        period=period,
        batch_ids=ids,
        new_devices=await _count_except(
            db, _keys(model, model.device_key, [batch.id]), _keys(model, model.device_key, ids)
        ),
        removed_devices=await _count_except(
            db, _keys(model, model.device_key, ids), _keys(model, model.device_key, [batch.id])
        ),
        new_companies=await _count_except(
            db, _keys(model, name, [batch.id]), _keys(model, name, ids)
        ),
    )


async def preview(db: AsyncSession, batch: ImportBatch) -> Preview | None:
    """None until the batch has been loaded (its source is known)."""
    if batch.source_type is None or batch.row_count is None:
        return None
    model, company = _SOURCES[batch.source_type]
    mine = model.batch_id == batch.id
    unique = await db.scalar(select(func.count(distinct(model.device_key))).where(mine))
    blank = await db.scalar(
        select(func.count()).select_from(model).where(mine, model.device_key.is_(None))
    )
    if model is AxAgreementLine:
        rows = await db.execute(
            select(model.ax_entity, func.count()).where(mine).group_by(model.ax_entity)
        )
        per_sheet = {entity: n for entity, n in rows}
    else:
        sheet = (batch.sheet_names or [batch.original_filename])[0]
        per_sheet = {sheet: batch.row_count}
    issue_rows = await db.execute(
        select(ImportIssue.severity, ImportIssue.code, func.count().label("n"))
        .where(ImportIssue.batch_id == batch.id)
        .group_by(ImportIssue.severity, ImportIssue.code)
        .order_by(func.count().desc(), ImportIssue.code)
        .limit(TOP_ISSUE_CODES)
    )
    return Preview(
        rows_read=batch.row_count,
        rows_rejected=batch.rejected_count or 0,
        unique_devices=int(unique or 0),
        blank_key_rows=int(blank or 0),
        rows_per_sheet=per_sheet,
        issues_by_code=[(s, c, n) for s, c, n in issue_rows],
        previous=await _previous(db, batch, model, company),
    )
