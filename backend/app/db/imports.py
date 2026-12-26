"""The import job (plan 5, steps 2 to 5): detect, parse, check, then load into staging.

The batch moves uploaded -> validating -> needs_review; -> needs_mapping with an issue when a
person must match its columns (ADR 0010), which reads it again; or -> failed with an issue.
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

from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import matches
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
from app.imports.match import Match
from app.imports.parse import Parsed, Reading, read_file
from app.imports.period_checks import ax_file_date_issues, check_invoice_period
from app.imports.units import UnitListing
from app.imports.workbook import sheet_names

log = logging.getLogger("app.imports")

IMPORT_JOB = "import_batch"
UNKNOWN_SOURCE_MESSAGE = (
    "{file}: not a 3DT invoice, AX agreements or unit listing as it stands; match its columns"
)
# Refusals a person can put right by matching the columns or giving what the file leaves out.
MATCHABLE = ("unknown_source", "missing_columns", "snapshot_missing", "ax_entity_required")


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


def _batch_values(reading: Reading, path: Path, issues: Sequence[Issue]) -> dict[str, Any]:
    parsed = reading.parsed
    detected: date | None = None
    if isinstance(parsed, InvoiceFile):
        year, month = (int(p) for p in parsed.period.split("-"))
        detected = date(year, month, 1)
    return {
        "source_type": reading.profile.source,
        "sheet_names": sheet_names(path),
        "header_row": reading.profile.header_row,
        "row_count": len(parsed.units if isinstance(parsed, UnitListing) else parsed.lines),
        # Rows of the file not loaded: AX copies of a line already read from an earlier sheet.
        "rejected_count": sum(1 for i in issues if i.code == "ax_duplicate_line"),
        "detected_period": detected,
        "snapshot_at": parsed.snapshot_at if isinstance(parsed, UnitListing) else None,
        "status": "needs_review",
    }


def _read_and_check(
    path: Path, batch: ImportBatch, saved: Sequence[Match]
) -> tuple[Reading, list[Issue]]:
    period = _period(batch.period)
    by_person = batch.column_match is not None and batch.column_match["how"] == matches.PERSON
    reading = read_file(
        path,
        period=period,
        ax_entity=batch.ax_entity,
        match=matches.to_match(batch.column_match) if by_person else None,
        saved=saved,
        report_date=matches.report_date(batch.column_match),
    )
    parsed, issues = reading.parsed, list(reading.parsed.issues)
    if isinstance(parsed, InvoiceFile):
        check_invoice_period(parsed.period, upload_period=period, file_name=batch.original_filename)
    elif isinstance(parsed, AxFile):
        issues += ax_file_date_issues(batch.original_filename, period=period)
    return reading, issues


async def _locked_batch(db: AsyncSession, batch_id: int) -> ImportBatch:
    batch = await db.scalar(select(ImportBatch).where(ImportBatch.id == batch_id).with_for_update())
    if batch is None:
        raise PermanentJobError(f"batch {batch_id} does not exist")
    return batch


async def _clear(db: AsyncSession, batch_id: int) -> None:
    """Take out what an earlier reading of the file loaded; nobody has confirmed it."""
    for model in (TdInvoiceLine, AxAgreementLine, UnitSnapshotRow, ImportIssue):
        await db.execute(delete(model).where(model.batch_id == batch_id))


async def _stop(
    sm: async_sessionmaker[AsyncSession], batch_id: int, file_name: str, exc: ImportFileError
) -> str:
    """The file was not loaded: wait for a person to match its columns, or fail. Returns which."""
    # An unknown file's first row may be data, so its message names no cells.
    message = (
        UNKNOWN_SOURCE_MESSAGE.format(file=file_name) if exc.code == "unknown_source" else str(exc)
    )
    async with sm.begin() as db:
        batch = await _locked_batch(db, batch_id)
        by_person = batch.column_match is not None and batch.column_match["how"] == matches.PERSON
        await _clear(db, batch_id)
        for name in ("source_type", "row_count", "rejected_count", "header_row", "sheet_names"):
            setattr(batch, name, None)
        db.add(ImportIssue(batch_id=batch_id, severity="error", code=exc.code, message=message))
        # After a person's match the cause may be the match, so they can change it.
        batch.status = "needs_mapping" if by_person or exc.code in MATCHABLE else "failed"
        return batch.status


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
            saved = [matches.as_match(m) for m in await matches.saved_matches(db)]
        path = stored_path(upload_dir, batch.sha256, batch.original_filename)
        try:
            reading, issues = await asyncio.to_thread(_read_and_check, path, batch, saved)
        except ImportFileError as exc:
            status = await _stop(sm, batch_id, batch.original_filename, exc)
            log.warning("import: batch %s is %s: %s", batch_id, status, exc.code)
            if status == "needs_mapping":
                return {"batch_id": batch_id, "status": status}
            raise PermanentJobError(f"batch {batch_id} failed: {exc.code}") from None

        model, records = _records(batch_id, reading.parsed)
        values = _batch_values(reading, path, issues)
        async with sm.begin() as db:
            batch = await _locked_batch(db, batch_id)
            if batch.status != "validating":  # another run got here first
                return {"batch_id": batch_id, "status": batch.status}
            await _clear(db, batch_id)
            await copy_rows(db, model, records)
            if issues:
                await db.execute(insert(ImportIssue), _issue_rows(batch_id, issues))
            for name, value in values.items():
                setattr(batch, name, value)
            if batch.source_type == "ax":  # it holds every distributor's devices (ADR 0017)
                batch.distributor_id = None
            batch.column_match = await matches.after_reading(db, batch, reading)
        log.info("import: batch %s loaded %s rows", batch_id, values["row_count"])
        return {"batch_id": batch_id, "status": "needs_review", "rows": values["row_count"]}

    return handle
