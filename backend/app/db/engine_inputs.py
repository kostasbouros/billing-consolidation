"""The engine's inputs, rebuilt from staging rows (the Phase 4 run job calls these).

Each staging row becomes the parser record it was loaded from, field by field, so the engine
sees exactly what it would have seen from the file.

Several AX batches for one period are merged in load order (batch id, then row): a line whose
(Συμφωνία, Αρ.Γρ.) was already read from an earlier batch is dropped, as the parser does for
sheets. This is how two AX CSV files of one period are de-duplicated against each other;
staging rows are never edited.
"""

from dataclasses import fields
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AxAgreementLine, ImportBatch, TdInvoiceLine, UnitSnapshotRow
from app.imports.ax import AxFile, AxLine
from app.imports.errors import Issue
from app.imports.invoice import InvoiceFile, InvoiceLine
from app.imports.units import Unit, UnitListing


def _record[T](cls: type[T], row: Any) -> T:
    return cls(**{f.name: getattr(row, f.name) for f in fields(cls)})  # type: ignore[arg-type]


async def _batch(db: AsyncSession, batch_id: int) -> ImportBatch:
    batch = await db.get(ImportBatch, batch_id)
    if batch is None:
        raise LookupError(f"batch {batch_id} does not exist")
    return batch


def _period(day: date) -> str:
    return f"{day.year:04d}-{day.month:02d}"


async def invoice_from_batch(db: AsyncSession, batch_id: int) -> InvoiceFile:
    batch = await _batch(db, batch_id)
    rows = await db.scalars(
        select(TdInvoiceLine).where(TdInvoiceLine.batch_id == batch_id).order_by(TdInvoiceLine.id)
    )
    period = batch.detected_period or batch.period
    return InvoiceFile(_period(period), [_record(InvoiceLine, r) for r in rows], [])


async def units_from_batch(db: AsyncSession, batch_id: int) -> UnitListing:
    batch = await _batch(db, batch_id)
    if batch.snapshot_at is None:
        raise LookupError(f"batch {batch_id} is not a loaded unit listing")
    rows = await db.scalars(
        select(UnitSnapshotRow)
        .where(UnitSnapshotRow.batch_id == batch_id)
        .order_by(UnitSnapshotRow.id)
    )
    return UnitListing(batch.snapshot_at, [_record(Unit, r) for r in rows], [])


async def ax_from_batches(db: AsyncSession, batch_ids: list[int]) -> AxFile:
    rows = await db.scalars(
        select(AxAgreementLine)
        .where(AxAgreementLine.batch_id.in_(batch_ids))
        .order_by(AxAgreementLine.batch_id, AxAgreementLine.id)
    )
    lines: list[AxLine] = []
    issues: list[Issue] = []
    first: dict[tuple[str, str], tuple[int, AxLine]] = {}
    for row in rows:
        line = _record(AxLine, row)
        if line.agreement is None or line.line_no is None:
            lines.append(line)
            continue
        key = (line.agreement, line.line_no)
        if key not in first:
            first[key] = (row.batch_id, line)
            lines.append(line)
            continue
        kept_batch, kept = first[key]
        same = kept.kept_values() == line.kept_values()
        issues.append(
            Issue(
                "ax_duplicate_line",
                "info" if same else "warning",
                f"Same Συμφωνία and Αρ.Γρ. as batch {kept_batch}, sheet '{kept.ax_entity}' "
                f"row {kept.source_row}"
                + ("" if same else "; other columns differ")
                + "; this copy was dropped",
                sheet=line.ax_entity,
                row=line.source_row,
            )
        )
    return AxFile(lines, issues)
