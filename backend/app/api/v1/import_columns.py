"""Matching a file's columns by hand (ADR 0010). GET gives the page: what the file holds and
what the portal suggests. POST takes a person's choice and reads the file again with it.

The example values are read from the stored file for each answer: they are not saved or logged,
and only people who may upload get them. Dropped columns are never offered."""

import asyncio
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, Field, NaiveDatetime
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_now, get_origin, get_sm, get_upload_dir
from app.api.problems import Problem
from app.api.v1.imports import NOT_FOUND, BatchOut, batches_out
from app.auth.deps import require
from app.auth.models import User
from app.db import audit, batches, jobs, matches, periods
from app.db.imports import IMPORT_JOB, stored_path
from app.db.models import ImportBatch
from app.imports.errors import ImportFileError
from app.imports.match import (
    BY_SOURCE,
    HEADER_ROWS,
    BadMatch,
    Match,
    best_header_row,
    best_source,
    check_match,
    inspect,
    names_on,
    suggest,
)
from app.imports.parse import Opened, is_csv, open_file
from app.imports.profiles import AX, PROFILES, Profile, Source
from app.imports.units import needs_report_date
from app.imports.workbook import Sheet

router = APIRouter(prefix="/imports", tags=["imports"])

Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
Uploads = Annotated[Path, Depends(get_upload_dir)]
Uploader = Annotated[User, Depends(require("imports:create"))]
REFUSED = {"description": "Already confirmed or replaced, still being read, or a locked month"}


class HeadingOut(BaseModel):
    name: str
    filled: int = Field(description="Rows with a value in this column")
    examples: list[str] = Field(description="Up to 3 different values")
    warnings: dict[str, str] = Field(
        description="Kind of field -> why these values do not look like it: empty, mostly_empty, "
        "repeated, not_dates, not_elapsed or not_numbers"
    )


class FieldOut(BaseModel):
    field: str
    header: str = Field(description="The column's usual name")
    kind: str
    required: bool
    heading: str | None = Field(description="The file's column the portal suggests")
    sure: Literal["same", "saved", "check"] | None


class SourceFields(BaseModel):
    source_type: Source
    fields: list[FieldOut]
    either: list[list[str]] = Field(description="Of each group, at least one field is needed")


class ColumnsOut(BaseModel):
    file_name: str
    source_type: Source = Field(description="The kind of file it looks like")
    header_row: int
    header_rows: int = Field(description="Rows that may hold the headings: 1 to this")
    needs_report_date: bool = Field(description="As a unit listing, its date must be given")
    needs_ax_entity: bool = Field(description="As AX agreements, its business line must be given")
    ax_entity: str | None
    headings: list[HeadingOut]
    sources: list[SourceFields]


class ColumnsIn(BaseModel):
    source_type: Source
    header_row: int = Field(ge=1, le=HEADER_ROWS)
    columns: dict[str, str] = Field(description="Field -> the file's heading")
    report_date: NaiveDatetime | None = Field(
        default=None, description="Athens time; for a unit listing that does not give it"
    )
    ax_entity: str | None = Field(default=None, description="41 or 49; for an AX CSV")


async def _open_batch(db: AsyncSession, batch: ImportBatch | None) -> ImportBatch:
    """The batch, if its columns may still be matched."""
    if batch is None:
        raise Problem(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    if batch.status not in ("needs_mapping", "needs_review"):
        raise Problem(
            status.HTTP_409_CONFLICT,
            f"Only an import that waits for columns or review can be matched; "
            f"this one is {batch.status}",
        )
    period = await periods.get_period(db, batch.period)
    if period is not None and period.status == "locked":
        raise Problem(status.HTTP_409_CONFLICT, "The period is locked")
    return batch


async def _opened(path: Path, limit: int | None = None) -> Opened:
    try:
        return await asyncio.to_thread(open_file, path, limit=limit)
    except FileNotFoundError:
        raise Problem(status.HTTP_404_NOT_FOUND, "The original file is no longer kept") from None
    except ImportFileError as exc:
        raise Problem(status.HTTP_409_CONFLICT, str(exc)) from None


def _read(profile: Profile, sheets: list[Sheet]) -> list[Sheet]:
    """The sheets this source is read from."""
    return sheets if profile.all_sheets else sheets[:1]


def _page(opened: Opened, batch: ImportBatch, header_row: int | None) -> ColumnsOut:
    used = matches.to_match(batch.column_match)
    if used is not None and header_row in (None, used.header_row):
        header_row = used.header_row
        sheets = opened.having(header_row, used.columns.values())
    else:
        used, sheets = None, opened.widest()
        header_row = header_row or batch.header_row or best_header_row(sheets)
    suggested = {
        p.source: suggest(p, names_on(_read(p, sheets), header_row), used) for p in PROFILES
    }
    return ColumnsOut(
        file_name=batch.original_filename,
        source_type=used.source if used is not None else best_source(suggested),
        header_row=header_row,
        header_rows=min(HEADER_ROWS, max((len(s.rows) for s in sheets), default=1)) or 1,
        needs_report_date=needs_report_date(sheets[0], header_row),
        needs_ax_entity=is_csv(Path(batch.original_filename)),
        ax_entity=batch.ax_entity,
        headings=[
            HeadingOut(
                name=c.name,
                filled=c.filled,
                examples=c.examples,
                warnings={str(k): v for k, v in c.warnings.items()},
            )
            for c in inspect(sheets, header_row)
        ],
        sources=[
            SourceFields(
                source_type=p.source,
                either=[list(group) for group in p.either],
                fields=[
                    FieldOut(
                        field=c.field,
                        header=c.header,
                        kind=c.kind,
                        required=c.required,
                        heading=suggested[p.source].get(c.field, (None, None))[0],
                        sure=suggested[p.source].get(c.field, (None, None))[1],
                    )
                    for c in p.columns
                ],
            )
            for p in PROFILES
        ],
    )


@router.get("/{batch_id}/columns", responses={404: {}, 409: REFUSED})
async def get_columns(
    batch_id: int,
    sm: Sm,
    _: Uploader,
    upload_dir: Uploads,
    response: Response,
    header_row: Annotated[int | None, Query(ge=1, le=HEADER_ROWS)] = None,
) -> ColumnsOut:
    """The file's columns and what each could be. header_row: another row than the suggested."""
    async with sm() as db:
        batch = await _open_batch(db, await batches.get_batch(db, batch_id))
    opened = await _opened(stored_path(upload_dir, batch.sha256, batch.original_filename))
    response.headers["Cache-Control"] = "no-store"
    return await asyncio.to_thread(_page, opened, batch, header_row)


def _checked(opened: Opened, body: ColumnsIn, *, csv: bool) -> Match:
    profile = BY_SOURCE[body.source_type]
    sheets = _read(profile, opened.having(body.header_row, body.columns.values()))
    try:
        check_match(profile, body.columns, names_on(sheets, body.header_row))
    except BadMatch as exc:
        raise Problem(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    if body.source_type == "unit_listing" and body.report_date is None:
        if needs_report_date(sheets[0], body.header_row):
            raise Problem(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Give the date and time of the report"
            )
    if body.source_type == "ax" and csv and body.ax_entity not in AX.sheet_labels:
        raise Problem(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Choose the business line: {', '.join(AX.sheet_labels)}",
        )
    return Match(body.source_type, body.header_row, body.columns)


@router.post(
    "/{batch_id}/columns",
    status_code=status.HTTP_202_ACCEPTED,
    responses={404: {}, 409: REFUSED, 422: {"description": "The match can't be used"}},
)
async def match_columns(
    batch_id: int,
    body: ColumnsIn,
    sm: Sm,
    user: Uploader,
    upload_dir: Uploads,
    origin: Annotated[audit.Origin, Depends(get_origin)],
    now: Annotated[datetime, Depends(get_now)],
) -> BatchOut:
    """Read the file again with these columns; its earlier, unconfirmed rows are replaced. The
    match is remembered for later files with the same headings."""
    async with sm() as db:
        batch = await _open_batch(db, await batches.get_batch(db, batch_id))
    path = stored_path(upload_dir, batch.sha256, batch.original_filename)
    match = _checked(await _opened(path, HEADER_ROWS), body, csv=is_csv(path))
    async with sm.begin() as db:
        batch = await _open_batch(db, await batches.lock_batch(db, batch_id))
        before = audit.snapshot(batch)
        batch.column_match = matches.chosen(
            match,
            given=body.report_date if body.source_type == "unit_listing" else None,
            user_id=user.id,
            now=now,
            before=matches.to_match(batch.column_match),
        )
        if body.source_type == "ax" and is_csv(path):
            batch.ax_entity = body.ax_entity
        batch.status = "uploaded"
        await jobs.add_job(db, IMPORT_JOB, {"batch_id": batch.id}, now=now, created_by=user.id)
        await audit.record(
            db,
            actor_id=user.id,
            action="import.match",
            entity="import_batch",
            entity_id=batch.id,
            before=before,
            after={
                "status": "uploaded",
                "source_type": body.source_type,
                "matched_columns": len(body.columns),
            },
            origin=origin,
        )
        await db.flush()
        await db.refresh(batch)
        return (await batches_out(db, [batch]))[0]
