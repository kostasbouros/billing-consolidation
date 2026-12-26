"""Imports (plan 6.2): upload source files; each becomes a batch with an import job."""

import asyncio
import hashlib
import json
import os
import stat
import uuid
from datetime import datetime
from pathlib import Path
from typing import IO, Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, Form, Header, Query, UploadFile, status
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api import pages
from app.api.deps import get_now, get_origin, get_sm, get_upload_dir
from app.api.problems import Problem
from app.api.v1.periods import PERIOD_PATTERN, first_day
from app.auth.deps import require
from app.auth.models import User
from app.db import audit, batches, distributors, jobs, periods, preview
from app.db.imports import IMPORT_JOB, stored_path
from app.db.models import IdempotencyKey, ImportBatch
from app.db.removal import hold_stored_files
from app.imports.profiles import AX, Source

router = APIRouter(prefix="/imports", tags=["imports"])

ACCEPTED = (".xlsx", ".csv")
CHUNK = 1024 * 1024
UPLOAD_ENDPOINT = "POST /imports"


class UploadedBatch(BaseModel):
    batch_id: int
    job_id: int
    file_name: str


class UploadResult(BaseModel):
    batches: list[UploadedBatch]


class Saved:
    def __init__(self, name: str, temp: Path, sha256: str, size: int) -> None:
        self.name, self.temp, self.sha256, self.size = name, temp, sha256, size


def save_upload(source: IO[bytes], name: str, incoming: Path, limit: int) -> Saved:
    """Copy the upload to a temporary file, hashing it, and stop once it is over the limit."""
    incoming.mkdir(parents=True, exist_ok=True)
    temp = incoming / uuid.uuid4().hex
    digest, size = hashlib.sha256(), 0
    with temp.open("wb") as out:
        while chunk := source.read(CHUNK):
            size += len(chunk)
            if size > limit:
                out.close()
                temp.unlink()
                raise Problem(
                    status.HTTP_413_CONTENT_TOO_LARGE,
                    f"{name}: larger than {limit // (1024 * 1024)} MB",
                    file=name,
                )
            digest.update(chunk)
            out.write(chunk)
    return Saved(name, temp, digest.hexdigest(), size)


def keep_upload(saved: Saved, upload_dir: Path) -> None:
    """Move the file to its SHA-256 name, read-only. The same bytes may already be there
    (a batch that failed); they are identical, so the copy is dropped."""
    target = stored_path(upload_dir, saved.sha256, saved.name)
    if target.exists():
        saved.temp.unlink()
        return
    os.replace(saved.temp, target)
    target.chmod(stat.S_IREAD | stat.S_IRGRP)


def discard_uploads(saved: list[Saved]) -> None:
    for s in saved:
        s.temp.unlink(missing_ok=True)


def _request_hash(
    period: str, ax_entity: str | None, distributor_id: int | None, saved: list[Saved]
) -> str:
    text = json.dumps([period, ax_entity, distributor_id, sorted(s.sha256 for s in saved)])
    return hashlib.sha256(text.encode()).hexdigest()


async def _check_distributor(db: AsyncSession, distributor_id: int | None) -> None:
    if distributor_id is not None and await distributors.offered(db, distributor_id) is None:
        raise Problem(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "This distributor is not on the list any more"
        )


async def record_upload(
    db: AsyncSession,
    uploaded_by: int | None,
    period: str,
    ax_entity: str | None,
    distributor_id: int | None,
    saved: list[Saved],
    now: datetime,
    origin: audit.Origin,
) -> UploadResult:
    day = first_day(period)
    row = await periods.hold_period(db, day)
    if row is None:
        raise Problem(status.HTTP_409_CONFLICT, f"Period {period} is not open; open it first")
    if row.status == "locked":
        raise Problem(status.HTTP_409_CONFLICT, f"Period {period} is locked")
    await _check_distributor(db, distributor_id)
    seen: dict[str, str] = {}
    for s in saved:
        if s.sha256 in seen:
            raise Problem(
                status.HTTP_409_CONFLICT, f"{s.name} is the same file as {seen[s.sha256]}"
            )
        seen[s.sha256] = s.name
    await hold_stored_files(db)
    existing = await batches.live_batches_by_sha(db, list(seen))
    for s in saved:
        if s.sha256 in existing:
            raise Problem(
                status.HTTP_409_CONFLICT,
                f"{s.name} was already imported",
                batch_id=existing[s.sha256],
            )
    result: list[UploadedBatch] = []
    for s in saved:
        batch = ImportBatch(
            period=day,
            original_filename=s.name,
            sha256=s.sha256,
            size_bytes=s.size,
            ax_entity=ax_entity,
            distributor_id=distributor_id,
            uploaded_by=uploaded_by,
        )
        db.add(batch)
        await db.flush()
        await db.refresh(batch)  # server defaults (status) for the audit row
        await audit.record(
            db,
            actor_id=uploaded_by,
            action="import.upload",
            entity="import_batch",
            entity_id=batch.id,
            after=audit.snapshot(batch),
            origin=origin,
        )
        job_id = await jobs.add_job(
            db, IMPORT_JOB, {"batch_id": batch.id}, now=now, created_by=uploaded_by
        )
        result.append(UploadedBatch(batch_id=batch.id, job_id=job_id, file_name=s.name))
    return UploadResult(batches=result)


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=UploadResult,
    responses={
        409: {"description": "Period not open or locked, or a file already imported"},
        413: {"description": "A file is over the size limit"},
        415: {"description": "A file is not .xlsx or .csv"},
        422: {"description": "Idempotency-Key reused for a different request"},
    },
)
async def upload(
    files: Annotated[list[UploadFile], File(description="One or more .xlsx or .csv files")],
    period: Annotated[str, Form(pattern=PERIOD_PATTERN, examples=["2026-11"])],
    user: Annotated[User, Depends(require("imports:create"))],
    sm: Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)],
    upload_dir: Annotated[Path, Depends(get_upload_dir)],
    now: Annotated[datetime, Depends(get_now)],
    origin: Annotated[audit.Origin, Depends(get_origin)],
    ax_entity: Annotated[
        str | None, Form(description="AX business line (41 or 49); needed for an AX CSV")
    ] = None,
    distributor_id: Annotated[
        int | None, Form(description="Whose 3DTracking files they are; an AX file has none")
    ] = None,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> Any:
    if ax_entity is not None and ax_entity not in AX.sheet_labels:
        raise Problem(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"ax_entity must be one of {', '.join(AX.sheet_labels)}",
        )
    for f in files:
        name = Path(f.filename or "").name
        if Path(name).suffix.lower() not in ACCEPTED:
            raise Problem(
                status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                f"{name or 'a file'}: only .xlsx and .csv files can be imported "
                "(save an .xls as .xlsx)",
                file=name,
            )
    async with sm() as db:
        limit = int(await batches.setting(db, "upload_max_mb") or 50) * 1024 * 1024
    saved: list[Saved] = []
    try:
        for f in files:
            name = Path(f.filename or "").name
            saved.append(
                await asyncio.to_thread(save_upload, f.file, name, upload_dir / ".incoming", limit)
            )
        request_hash = _request_hash(period, ax_entity, distributor_id, saved)
        async with sm.begin() as db:
            if idempotency_key is not None:
                earlier = await batches.idempotent_response(
                    db, user.id, UPLOAD_ENDPOINT, idempotency_key
                )
                if earlier is not None:
                    if earlier.request_hash != request_hash:
                        raise Problem(
                            status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "This Idempotency-Key was used for a different upload",
                        )
                    return JSONResponse(earlier.response, status_code=earlier.status_code)
            result = await record_upload(
                db, user.id, period, ax_entity, distributor_id, saved, now, origin
            )
            if idempotency_key is not None:
                db.add(
                    IdempotencyKey(
                        key=idempotency_key,
                        user_id=user.id,
                        endpoint=UPLOAD_ENDPOINT,
                        request_hash=request_hash,
                        status_code=status.HTTP_202_ACCEPTED,
                        response=result.model_dump(),
                    )
                )
            for s in saved:
                await asyncio.to_thread(keep_upload, s, upload_dir)
        return result
    except IntegrityError:
        # Another upload of the same file committed first.
        raise Problem(status.HTTP_409_CONFLICT, "A file in this upload was just imported") from None
    finally:
        discard_uploads(saved)


class ColumnMatchOut(BaseModel):
    """How the file's columns were matched, when not by their exact names."""

    how: Literal["similar", "saved", "person"]
    by: str | None = Field(description="Whose match: the person of this file or of the saved one")
    at: datetime | None


class BatchOut(BaseModel):
    id: int
    period: str
    status: str
    source_type: str | None
    original_filename: str
    size_bytes: int
    sha256: str
    ax_entity: str | None
    distributor_id: int | None = Field(description="As in /distributors; never of an AX file")
    sheet_names: list[str] | None
    header_row: int | None
    detected_period: str | None
    snapshot_at: datetime | None
    row_count: int | None
    rejected_count: int | None
    uploaded_by: int | None
    uploaded_at: datetime
    confirmed_by: int | None
    confirmed_at: datetime | None
    superseded_by: int | None
    column_match: ColumnMatchOut | None

    @classmethod
    def of(cls, b: ImportBatch, names: dict[int, str]) -> "BatchOut":
        m = b.column_match
        return cls(
            id=b.id,
            period=b.period.strftime("%Y-%m"),
            status=b.status,
            source_type=b.source_type,
            original_filename=b.original_filename,
            size_bytes=b.size_bytes,
            sha256=b.sha256,
            ax_entity=b.ax_entity,
            distributor_id=b.distributor_id,
            sheet_names=b.sheet_names,
            header_row=b.header_row,
            detected_period=b.detected_period.strftime("%Y-%m") if b.detected_period else None,
            snapshot_at=b.snapshot_at,
            row_count=b.row_count,
            rejected_count=b.rejected_count,
            uploaded_by=b.uploaded_by,
            uploaded_at=b.created_at,
            confirmed_by=b.confirmed_by,
            confirmed_at=b.confirmed_at,
            superseded_by=b.superseded_by,
            column_match=None
            if m is None
            else ColumnMatchOut(how=m["how"], by=names.get(m.get("by") or 0), at=m.get("at")),
        )


async def batches_out(db: AsyncSession, rows: list[ImportBatch]) -> list[BatchOut]:
    ids = {b.column_match["by"] for b in rows if b.column_match and b.column_match.get("by")}
    names = await batches.user_names(db, ids)
    return [BatchOut.of(b, names) for b in rows]


class IssueOut(BaseModel):
    id: int
    severity: str
    code: str
    message: str
    sheet: str | None
    row: int | None
    column: str | None


Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
NOT_FOUND = "Import not found"


async def _batch_or_404(db: AsyncSession, batch_id: int) -> ImportBatch:
    batch = await batches.get_batch(db, batch_id)
    if batch is None:
        raise Problem(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return batch


@router.get("", dependencies=[Depends(require("imports:read"))])
async def list_imports(
    sm: Sm,
    period: Annotated[str | None, Query(pattern=PERIOD_PATTERN)] = None,
    source_type: Annotated[Source | None, Query()] = None,
    batch_status: Annotated[str | None, Query(alias="status")] = None,
    cursor: pages.Cursor = None,
    limit: pages.Limit = 50,
) -> pages.Page[BatchOut]:
    async with sm() as db:
        rows = await batches.list_batches(
            db,
            period=first_day(period) if period else None,
            source_type=source_type,
            status=batch_status,
            before_id=pages.decode(cursor),
            limit=limit,
        )
        items = await batches_out(db, rows)
    return pages.page(items, rows[-1].id if rows else None, limit)


@router.get("/{batch_id}", dependencies=[Depends(require("imports:read"))], responses={404: {}})
async def get_import(batch_id: int, sm: Sm) -> BatchOut:
    async with sm() as db:
        return (await batches_out(db, [await _batch_or_404(db, batch_id)]))[0]


@router.get(
    "/{batch_id}/issues", dependencies=[Depends(require("imports:read"))], responses={404: {}}
)
async def list_import_issues(
    batch_id: int, sm: Sm, cursor: pages.Cursor = None, limit: pages.Limit = 200
) -> pages.Page[IssueOut]:
    async with sm() as db:
        await _batch_or_404(db, batch_id)
        rows = await batches.list_issues(db, batch_id, after_id=pages.decode(cursor), limit=limit)
    items = [
        IssueOut(
            id=i.id,
            severity=i.severity,
            code=i.code,
            message=i.message,
            sheet=i.sheet,
            row=i.row,
            column=i.column_name,
        )
        for i in rows
    ]
    return pages.page(items, rows[-1].id if rows else None, limit)


@router.get(
    "/{batch_id}/download",
    dependencies=[Depends(require("imports:download"))],
    response_class=FileResponse,
    responses={404: {}},
)
async def download_import(
    batch_id: int, sm: Sm, upload_dir: Annotated[Path, Depends(get_upload_dir)]
) -> FileResponse:
    async with sm() as db:
        batch = await _batch_or_404(db, batch_id)
    path = stored_path(upload_dir, batch.sha256, batch.original_filename)
    if not await asyncio.to_thread(path.exists):
        raise Problem(status.HTTP_404_NOT_FOUND, "The original file is no longer kept")
    return FileResponse(path, filename=batch.original_filename)


profiles_router = APIRouter(prefix="/import-profiles", tags=["imports"])


class ProfileOut(BaseModel):
    source_type: str
    schema_version: int
    definition: dict[str, Any]


@profiles_router.get(
    "/{source_type}", dependencies=[Depends(require("profiles:read"))], responses={404: {}}
)
async def get_import_profile(source_type: str, sm: Sm) -> ProfileOut:
    async with sm() as db:
        row = await batches.get_profile(db, source_type)
    if row is None:
        raise Problem(status.HTTP_404_NOT_FOUND, "Import profile not found")
    return ProfileOut(
        source_type=row.source_type, schema_version=row.schema_version, definition=row.definition
    )


class IssueCount(BaseModel):
    severity: str
    code: str
    count: int


class PreviousOut(BaseModel):
    period: str
    batch_ids: list[int]
    new_devices: int
    removed_devices: int
    new_companies: int


class PreviewOut(BaseModel):
    rows_read: int
    rows_rejected: int
    unique_devices: int
    blank_key_rows: int
    rows_per_sheet: dict[str, int]
    issues_by_code: list[IssueCount]
    previous: PreviousOut | None


@router.get(
    "/{batch_id}/preview",
    dependencies=[Depends(require("imports:read"))],
    responses={404: {}, 409: {"description": "Not loaded yet"}},
)
async def preview_import(batch_id: int, sm: Sm) -> PreviewOut:
    async with sm() as db:
        result = await preview.preview(db, await _batch_or_404(db, batch_id))
    if result is None:
        raise Problem(status.HTTP_409_CONFLICT, "The import has not been loaded yet")
    prev = result.previous
    return PreviewOut(
        rows_read=result.rows_read,
        rows_rejected=result.rows_rejected,
        unique_devices=result.unique_devices,
        blank_key_rows=result.blank_key_rows,
        rows_per_sheet=result.rows_per_sheet,
        issues_by_code=[
            IssueCount(severity=s, code=c, count=n) for s, c, n in result.issues_by_code
        ],
        previous=None
        if prev is None
        else PreviousOut(
            period=prev.period.strftime("%Y-%m"),
            batch_ids=prev.batch_ids,
            new_devices=prev.new_devices,
            removed_devices=prev.removed_devices,
            new_companies=prev.new_companies,
        ),
    )


async def _locked_or_404(db: AsyncSession, batch_id: int) -> ImportBatch:
    batch = await batches.lock_batch(db, batch_id)
    if batch is None:
        raise Problem(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return batch


@router.post("/{batch_id}/confirm", responses={404: {}, 409: {}})
async def confirm_import(
    batch_id: int,
    sm: Sm,
    user: Annotated[User, Depends(require("imports:confirm"))],
    origin: Annotated[audit.Origin, Depends(get_origin)],
    now: Annotated[datetime, Depends(get_now)],
) -> BatchOut:
    async with sm.begin() as db:
        batch = await _locked_or_404(db, batch_id)
        if batch.status != "needs_review":
            raise Problem(
                status.HTTP_409_CONFLICT,
                f"Only an import waiting for review can be confirmed; this one is {batch.status}",
            )
        period = await periods.get_period(db, batch.period)
        if period is not None and period.status == "locked":
            raise Problem(status.HTTP_409_CONFLICT, "The period is locked")
        before = audit.snapshot(batch)
        batch.status, batch.confirmed_by, batch.confirmed_at = "ready", user.id, now
        await db.flush()
        await db.refresh(batch)
        await audit.record(
            db,
            actor_id=user.id,
            action="import.confirm",
            entity="import_batch",
            entity_id=batch.id,
            before=before,
            after=audit.snapshot(batch),
            origin=origin,
        )
        return (await batches_out(db, [batch]))[0]


class BatchDistributorIn(BaseModel):
    distributor_id: int | None = Field(description="null: none, as for a file of several")


@router.put("/{batch_id}/distributor", responses={404: {}, 409: {}})
async def set_import_distributor(
    batch_id: int,
    body: BatchDistributorIn,
    sm: Sm,
    user: Annotated[User, Depends(require("imports:create"))],
    origin: Annotated[audit.Origin, Depends(get_origin)],
) -> BatchOut:
    """Say whose 3DTracking file it is. Counts from the next run; finished runs keep theirs."""
    async with sm.begin() as db:
        # The month before the file, the order in which a removal takes them.
        period = await periods.hold_period(db, (await _batch_or_404(db, batch_id)).period)
        batch = await _locked_or_404(db, batch_id)
        if period is not None and period.status == "locked":
            raise Problem(status.HTTP_409_CONFLICT, "The period is locked")
        if batch.source_type == "ax":
            raise Problem(
                status.HTTP_409_CONFLICT, "An AX file holds the devices of every distributor"
            )
        await _check_distributor(db, body.distributor_id)
        before = audit.snapshot(batch)
        batch.distributor_id = body.distributor_id
        await db.flush()
        await db.refresh(batch)
        await audit.record(
            db,
            actor_id=user.id,
            action="import.distributor",
            entity="import_batch",
            entity_id=batch.id,
            before=before,
            after=audit.snapshot(batch),
            origin=origin,
        )
        return (await batches_out(db, [batch]))[0]


class SupersedeIn(BaseModel):
    by: int


@router.post("/{batch_id}/supersede", responses={404: {}, 409: {}})
async def supersede_import(
    batch_id: int,
    body: SupersedeIn,
    sm: Sm,
    user: Annotated[User, Depends(require("imports:confirm"))],
    origin: Annotated[audit.Origin, Depends(get_origin)],
) -> BatchOut:
    """Replace a ready batch by a newer one of the same source and period. Nothing is
    deleted: the old batch keeps its rows, so earlier runs stay reproducible."""
    async with sm.begin() as db:
        old = await _locked_or_404(db, batch_id)
        period = await periods.get_period(db, old.period)
        if period is not None and period.status == "locked":
            raise Problem(status.HTTP_409_CONFLICT, "The period is locked")
        new = await _locked_or_404(db, body.by)
        if old.status != "ready":
            raise Problem(status.HTTP_409_CONFLICT, "Only a ready import can be superseded")
        if new.id <= old.id or new.source_type != old.source_type or new.period != old.period:
            raise Problem(
                status.HTTP_409_CONFLICT,
                "The replacement must be a newer import of the same source and period",
            )
        if new.status not in ("needs_review", "ready"):
            raise Problem(status.HTTP_409_CONFLICT, "The replacement has not loaded")
        before = audit.snapshot(old)
        old.status, old.superseded_by = "superseded", new.id
        await db.flush()
        await db.refresh(old)
        await audit.record(
            db,
            actor_id=user.id,
            action="import.supersede",
            entity="import_batch",
            entity_id=old.id,
            before=before,
            after=audit.snapshot(old),
            origin=origin,
        )
        return (await batches_out(db, [old]))[0]
