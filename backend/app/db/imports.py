"""The import job (plan 5, steps 2 to 5): detect, parse, check, then load into staging.

The batch moves uploaded -> validating -> needs_review, or -> failed with an error issue.
Rows, issues and the status change commit in one transaction, so a job that runs twice (a
retry, or a worker that died) never loads a batch twice: the second run finds it already
past validating and does nothing.
"""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import asdict
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.jobs import Handler, PermanentJobError
from app.db.models import (
    AxAgreementLine,
    ImportBatch,
    ImportIssue,
    TdInvoiceLine,
    UnitSnapshotRow,
)
from app.imports.ax import AxFile
from app.imports.errors import ImportFileError, Issue
from app.imports.invoice import InvoiceFile
from app.imports.keys import device_key, vehicle_key
from app.imports.parse import Parsed, parse_file
from app.imports.period_checks import ax_file_date_issues, check_invoice_period
from app.imports.profiles import AX, INVOICE_3DT, UNIT_LISTING
from app.imports.workbook import sheet_names

log = logging.getLogger("app.imports")

IMPORT_JOB = "import_batch"
UNKNOWN_SOURCE_MESSAGE = (
    "{file}: not a 3DT invoice, AX agreements or unit listing; no known header row was found"
)


def stored_path(upload_dir: Path, sha256: str, original_filename: str) -> Path:
    """Where an upload is kept: its SHA-256 plus the original extension (the parser needs it)."""
    return upload_dir / f"{sha256}{Path(original_filename).suffix.lower()}"


def _period(day: date) -> str:
    return f"{day.year:04d}-{day.month:02d}"


def _utc(value: Any) -> Any:
    """Parsed datetimes are UTC; timestamptz columns want that said."""
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def _key(text: str | None) -> str | None:
    return (device_key(text) or None) if text else None


def _vehicle(text: str | None) -> str | None:
    return vehicle_key(text) if text else None


def _records(batch_id: int, parsed: Parsed) -> tuple[type[Any], list[dict[str, Any]]]:
    """Staging rows: the parser record's fields, plus batch_id and the two match keys."""
    if isinstance(parsed, InvoiceFile):
        year, month = (int(p) for p in parsed.period.split("-"))
        period = date(year, month, 1)
        return TdInvoiceLine, [
            {
                **asdict(line),
                "batch_id": batch_id,
                "period": period,
                "device_key": _key(line.imei),
                "vehicle_key": _vehicle(line.unit_name),
            }
            for line in parsed.lines
        ]
    if isinstance(parsed, AxFile):
        return AxAgreementLine, [
            {
                **asdict(line),
                "batch_id": batch_id,
                "device_key": _key(line.serial),
                "vehicle_key": _vehicle(line.vehicle_plate),
            }
            for line in parsed.lines
        ]
    return UnitSnapshotRow, [
        {
            **asdict(unit),
            "batch_id": batch_id,
            "snapshot_at": parsed.snapshot_at,
            "device_key": _key(unit.identifier),
            "vehicle_key": _vehicle(unit.unit_name),
        }
        for unit in parsed.units
    ]


async def copy_rows(db: AsyncSession, model: type[Any], records: Sequence[dict[str, Any]]) -> None:
    """COPY through the session's own asyncpg connection, inside its transaction."""
    if not records:
        return
    columns = list(records[0])
    connection = await db.connection()
    raw = await connection.get_raw_connection()
    table = model.__table__
    await raw.driver_connection.copy_records_to_table(  # type: ignore[union-attr]
        table.name,
        schema_name=table.schema,
        columns=columns,
        records=[tuple(_utc(r[c]) for c in columns) for r in records],
    )


def _issue_rows(batch_id: int, issues: Sequence[Issue]) -> list[dict[str, Any]]:
    return [
        {
            "batch_id": batch_id,
            "severity": i.severity,
            "code": i.code,
            "message": i.message,
            "sheet": i.sheet,
            "row": i.row,
            "column_name": i.column,
        }
        for i in issues
    ]


def _batch_values(parsed: Parsed, path: Path, issues: Sequence[Issue]) -> dict[str, Any]:
    if isinstance(parsed, InvoiceFile):
        year, month = (int(p) for p in parsed.period.split("-"))
        source, rows, header_row = INVOICE_3DT.source, len(parsed.lines), INVOICE_3DT.header_row
        extra: dict[str, Any] = {"detected_period": date(year, month, 1)}
    elif isinstance(parsed, AxFile):
        source, rows, header_row = AX.source, len(parsed.lines), AX.header_row
        extra = {}
    else:
        source, rows, header_row = UNIT_LISTING.source, len(parsed.units), UNIT_LISTING.header_row
        extra = {"snapshot_at": parsed.snapshot_at}
    return {
        "source_type": source,
        "sheet_names": sheet_names(path),
        "header_row": header_row,
        "row_count": rows,
        # Rows of the file not loaded: AX copies of a line already read from an earlier sheet.
        "rejected_count": sum(1 for i in issues if i.code == "ax_duplicate_line"),
        "status": "needs_review",
        **extra,
    }


def _parse_and_check(path: Path, batch: ImportBatch) -> tuple[Parsed, list[Issue]]:
    period = _period(batch.period)
    parsed = parse_file(path, period=period, ax_entity=batch.ax_entity)
    issues = list(parsed.issues)
    if isinstance(parsed, InvoiceFile):
        check_invoice_period(parsed.period, upload_period=period, file_name=batch.original_filename)
    elif isinstance(parsed, AxFile):
        issues += ax_file_date_issues(batch.original_filename, period=period)
    return parsed, issues


async def _locked_batch(db: AsyncSession, batch_id: int) -> ImportBatch:
    batch = await db.scalar(select(ImportBatch).where(ImportBatch.id == batch_id).with_for_update())
    if batch is None:
        raise PermanentJobError(f"batch {batch_id} does not exist")
    return batch


async def _fail(
    sm: async_sessionmaker[AsyncSession], batch_id: int, file_name: str, exc: ImportFileError
) -> None:
    # An unknown file's first row may be data, so its message names no cells.
    message = (
        UNKNOWN_SOURCE_MESSAGE.format(file=file_name) if exc.code == "unknown_source" else str(exc)
    )
    async with sm.begin() as db:
        batch = await _locked_batch(db, batch_id)
        db.add(ImportIssue(batch_id=batch_id, severity="error", code=exc.code, message=message))
        batch.status = "failed"


def import_handler(upload_dir: Path) -> Handler:
    async def handle(
        payload: dict[str, Any], sm: async_sessionmaker[AsyncSession]
    ) -> dict[str, Any]:
        batch_id = int(payload["batch_id"])
        async with sm.begin() as db:
            batch = await _locked_batch(db, batch_id)
            if batch.status not in ("uploaded", "validating"):
                return {"batch_id": batch_id, "status": batch.status}
            batch.status = "validating"
        path = stored_path(upload_dir, batch.sha256, batch.original_filename)
        try:
            parsed, issues = await asyncio.to_thread(_parse_and_check, path, batch)
        except ImportFileError as exc:
            await _fail(sm, batch_id, batch.original_filename, exc)
            log.warning("import: batch %s failed: %s", batch_id, exc.code)
            raise PermanentJobError(f"batch {batch_id} failed: {exc.code}") from None

        model, records = _records(batch_id, parsed)
        values = _batch_values(parsed, path, issues)
        async with sm.begin() as db:
            batch = await _locked_batch(db, batch_id)
            if batch.status != "validating":  # another run got here first
                return {"batch_id": batch_id, "status": batch.status}
            await copy_rows(db, model, records)
            if issues:
                await db.execute(insert(ImportIssue), _issue_rows(batch_id, issues))
            for name, value in values.items():
                setattr(batch, name, value)
        log.info("import: batch %s loaded %s rows", batch_id, values["row_count"])
        return {"batch_id": batch_id, "status": "needs_review", "rows": values["row_count"]}

    return handle
