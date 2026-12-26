"""The engine's inputs, rebuilt from staging rows (the Phase 4 run job calls these).

Each staging row becomes the parser record it was loaded from, field by field, so the engine
sees exactly what it would have seen from the file.

A month may have several files of each kind (owner's decision, 2026-12-24). A newer file updates
the rows it shares with an older one and adds the others; rows it does not have stay. Newer means
uploaded later, but for a unit listing the later report. The same row is, for
- a 3DT invoice line: invoice number, device (else unit name) and service;
- an AX line: Συμφωνία and Αρ.Γρ.;
- a unit: its identifier.
Staging rows are never edited, so removing the newer file brings the older rows back.
"""

from collections.abc import Hashable
from dataclasses import fields
from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AxAgreementLine, ImportBatch, TdInvoiceLine, UnitSnapshotRow
from app.imports.ax import AxFile, AxLine
from app.imports.errors import Issue
from app.imports.invoice import InvoiceFile, InvoiceLine
from app.imports.keys import device_key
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


def _invoice_key(line: InvoiceLine) -> Hashable:
    device = device_key(line.imei or "") or f"unit {(line.unit_name or '').strip().upper()}"
    return (line.invoice or "").strip(), device, " ".join((line.service_name or "").upper().split())


async def invoices_from_batches(db: AsyncSession, batch_ids: list[int]) -> list[InvoiceFile]:
    """One file per batch, oldest first, each without the lines that a newer one has."""
    files: list[InvoiceFile] = []
    newer: set[Hashable] = set()
    for batch_id in sorted(batch_ids, reverse=True):
        batch = await _batch(db, batch_id)
        rows = await db.scalars(
            select(TdInvoiceLine)
            .where(TdInvoiceLine.batch_id == batch_id)
            .order_by(TdInvoiceLine.id)
        )
        lines = [_record(InvoiceLine, r) for r in rows]
        kept = [x for x in lines if _invoice_key(x) not in newer]
        newer |= {_invoice_key(x) for x in lines}
        files.append(InvoiceFile(_period(batch.detected_period or batch.period), kept, []))
    return files[::-1]


async def _dated(db: AsyncSession, batch_ids: list[int]) -> list[tuple[datetime, int]]:
    """(report date, batch) of the unit listings, the newest report first."""
    batches = [await _batch(db, b) for b in batch_ids]
    dated = [(b.snapshot_at, b.id) for b in batches if b.snapshot_at is not None]
    if not dated or len(dated) < len(batches):
        raise LookupError(f"batches {batch_ids} are not all loaded unit listings")
    return sorted(dated, reverse=True)


async def newest_listings(db: AsyncSession, batch_ids: list[int]) -> list[int]:
    """The unit listings in the order that decides which one a unit's row comes from."""
    return [batch_id for _, batch_id in await _dated(db, batch_ids)]


async def units_from_batches(db: AsyncSession, batch_ids: list[int]) -> UnitListing:
    """The newest report's units, then those that only older ones have."""
    dated = await _dated(db, batch_ids)
    units: list[Unit] = []
    seen: set[str] = set()
    for _, batch_id in dated:
        rows = await db.scalars(
            select(UnitSnapshotRow)
            .where(UnitSnapshotRow.batch_id == batch_id)
            .order_by(UnitSnapshotRow.id)
        )
        listed = [_record(Unit, r) for r in rows]
        units += [u for u in listed if device_key(u.identifier or "") not in seen]
        seen |= {key for u in listed if (key := device_key(u.identifier or ""))}
    return UnitListing(dated[0][0], units, [])


async def ax_from_batches(db: AsyncSession, batch_ids: list[int]) -> AxFile:
    """Each line once. An updated line keeps the place it had, as the engine reads in order."""
    rows = await db.scalars(
        select(AxAgreementLine)
        .where(AxAgreementLine.batch_id.in_(batch_ids))
        .order_by(AxAgreementLine.batch_id, AxAgreementLine.id)
    )
    lines: list[AxLine] = []
    issues: list[Issue] = []
    at: dict[tuple[str, str], int] = {}
    for row in rows:
        line = _record(AxLine, row)
        if line.agreement is None or line.line_no is None:
            lines.append(line)
            continue
        key = (line.agreement, line.line_no)
        if key not in at:
            at[key] = len(lines)
            lines.append(line)
            continue
        old = lines[at[key]]
        lines[at[key]] = line
        same = old.kept_values() == line.kept_values()
        issues.append(
            Issue(
                "ax_duplicate_line",
                "info" if same else "warning",
                f"Same Συμφωνία and Αρ.Γρ. in batch {row.batch_id}, sheet '{line.ax_entity}' "
                f"row {line.source_row}"
                + ("" if same else "; other columns differ")
                + "; this older copy was dropped",
                sheet=old.ax_entity,
                row=old.source_row,
            )
        )
    return AxFile(lines, issues)
