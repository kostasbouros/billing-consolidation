"""Imports (plan 6.2): upload source files; each becomes a batch with an import job."""

import asyncio
import hashlib
import json
import os
import stat
import uuid
from datetime import datetime
from pathlib import Path
from typing import IO, Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Header, UploadFile, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_now, get_sm, get_upload_dir
from app.api.problems import Problem
from app.api.v1.periods import PERIOD_PATTERN, first_day
from app.auth.deps import require
from app.auth.models import User
from app.db import batches, jobs, periods
from app.db.imports import IMPORT_JOB, stored_path
from app.db.models import IdempotencyKey, ImportBatch
from app.imports.profiles import AX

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


class _Saved:
    def __init__(self, name: str, temp: Path, sha256: str, size: int) -> None:
        self.name, self.temp, self.sha256, self.size = name, temp, sha256, size


def _save(source: IO[bytes], name: str, incoming: Path, limit: int) -> _Saved:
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
    return _Saved(name, temp, digest.hexdigest(), size)


def _keep(saved: _Saved, upload_dir: Path) -> None:
    """Move the file to its SHA-256 name, read-only. The same bytes may already be there
    (a batch that failed); they are identical, so the copy is dropped."""
    target = stored_path(upload_dir, saved.sha256, saved.name)
    if target.exists():
        saved.temp.unlink()
        return
    os.replace(saved.temp, target)
    target.chmod(stat.S_IREAD | stat.S_IRGRP)


def _discard(saved: list[_Saved]) -> None:
    for s in saved:
        s.temp.unlink(missing_ok=True)


def _request_hash(period: str, ax_entity: str | None, saved: list[_Saved]) -> str:
    text = json.dumps([period, ax_entity, sorted(s.sha256 for s in saved)])
    return hashlib.sha256(text.encode()).hexdigest()


async def _record(
    db: AsyncSession,
    user: User,
    period: str,
    ax_entity: str | None,
    saved: list[_Saved],
    now: datetime,
) -> UploadResult:
    day = first_day(period)
    row = await periods.get_period(db, day)
    if row is None:
        raise Problem(status.HTTP_409_CONFLICT, f"Period {period} is not open; open it first")
    if row.status == "locked":
        raise Problem(status.HTTP_409_CONFLICT, f"Period {period} is locked")
    seen: dict[str, str] = {}
    for s in saved:
        if s.sha256 in seen:
            raise Problem(
                status.HTTP_409_CONFLICT, f"{s.name} is the same file as {seen[s.sha256]}"
            )
        seen[s.sha256] = s.name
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
            uploaded_by=user.id,
        )
        db.add(batch)
        await db.flush()
        job_id = await jobs.add_job(
            db, IMPORT_JOB, {"batch_id": batch.id}, now=now, created_by=user.id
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
    ax_entity: Annotated[
        str | None, Form(description="AX business line (41 or 49); needed for an AX CSV")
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
    saved: list[_Saved] = []
    try:
        for f in files:
            name = Path(f.filename or "").name
            saved.append(
                await asyncio.to_thread(_save, f.file, name, upload_dir / ".incoming", limit)
            )
        request_hash = _request_hash(period, ax_entity, saved)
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
            result = await _record(db, user, period, ax_entity, saved, now)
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
                await asyncio.to_thread(_keep, s, upload_dir)
        return result
    except IntegrityError:
        # Another upload of the same file committed first.
        raise Problem(status.HTTP_409_CONFLICT, "A file in this upload was just imported") from None
    finally:
        _discard(saved)
