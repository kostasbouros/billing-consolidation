"""Scheduled import from a shared folder (Phase 10 spec). Off unless IMPORT_WATCH_DIR is set.

Every few minutes the worker looks at IMPORT_WATCH_DIR/<YYYY-MM>/ (and <YYYY-MM>/41/ or /49/
for an AX CSV, which needs its business line). Each file is taken as an upload for that month,
through the same checks as POST /imports, with no user: the batch has no uploader and its audit
row says "folder-import". Imported files move to processed/<YYYY-MM>/; refused ones to
failed/<YYYY-MM>/ with a .txt giving the reason, which names files, never cell values. A file
changed within SETTLE may still be copying, and one another program holds open cannot be read;
both are left for the next look. Windows clutter, Excel lock files and hidden names are skipped.
Confirming the batch stays a person's job on the Imports screen.
"""

import asyncio
import logging
import os
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.problems import Problem
from app.api.v1.imports import (
    ACCEPTED,
    Saved,
    discard_uploads,
    keep_upload,
    record_upload,
    save_upload,
)
from app.db import audit, batches
from app.db.jobs import Handler
from app.imports.profiles import AX

log = logging.getLogger("app.folder_import")

FOLDER_IMPORT_JOB = "folder_import"
SETTLE = timedelta(minutes=1)
MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
# Windows thumbnails and folder settings; names starting "." (copy tools' temporary files)
# or "~$" (Excel's lock file while someone has the workbook open) are skipped too.
CLUTTER = {"thumbs.db", "desktop.ini"}
ORIGIN = audit.Origin(user_agent="folder-import")


def _wanted(path: Path) -> bool:
    name = path.name
    return path.is_file() and not name.startswith((".", "~$")) and name.lower() not in CLUTTER


def _incoming(watch: Path) -> list[tuple[Path, str, str | None]]:
    """(file, month, AX business line) for every file waiting in a month folder."""
    found: list[tuple[Path, str, str | None]] = []
    for month in sorted(p for p in watch.iterdir() if p.is_dir() and MONTH.match(p.name)):
        for path in sorted(month.iterdir()):
            if path.is_dir() and path.name in AX.sheet_labels:
                found += [(f, month.name, path.name) for f in sorted(path.iterdir()) if _wanted(f)]
            elif _wanted(path):
                found.append((path, month.name, None))
    return found


def _move(path: Path, folder: Path) -> Path:
    """Into folder, keeping the name; a name already taken gets a number."""
    folder.mkdir(parents=True, exist_ok=True)
    target, n = folder / path.name, 1
    while target.exists():
        target, n = folder / f"{path.stem}-{n}{path.suffix}", n + 1
    os.replace(path, target)
    return target


async def _import_one(
    sm: async_sessionmaker[AsyncSession],
    path: Path,
    period: str,
    ax_entity: str | None,
    upload_dir: Path,
    now: datetime,
) -> None:
    """Record one file as an upload; Problem if it is refused."""
    if path.suffix.lower() not in ACCEPTED:
        raise Problem(415, f"{path.name}: only .xlsx and .csv files can be imported")
    async with sm() as db:
        limit = int(await batches.setting(db, "upload_max_mb") or 50) * 1024 * 1024
    saved: list[Saved] = []
    try:
        with path.open("rb") as source:
            saved.append(
                await asyncio.to_thread(
                    save_upload, source, path.name, upload_dir / ".incoming", limit
                )
            )
        async with sm.begin() as db:
            await record_upload(db, None, period, ax_entity, None, saved, now, ORIGIN)
            await asyncio.to_thread(keep_upload, saved[0], upload_dir)
    finally:
        discard_uploads(saved)


async def scan(
    sm: async_sessionmaker[AsyncSession], watch: Path, upload_dir: Path, *, now: datetime
) -> dict[str, int]:
    counts = {"imported": 0, "failed": 0, "waiting": 0}
    for path, period, ax_entity in _incoming(watch):
        if path.stat().st_mtime > (now - SETTLE).timestamp():
            counts["waiting"] += 1
            continue
        try:
            await _import_one(sm, path, period, ax_entity, upload_dir, now)
        except Problem as refused:
            moved = _move(path, watch / "failed" / period)
            moved.with_name(moved.name + ".txt").write_text(refused.title + "\n", encoding="utf-8")
            counts["failed"] += 1
            # The name may hold a customer's name; the .txt beside the file says which it was.
            log.warning("folder import: a file was refused (%s)", refused.status)
            continue
        except OSError as exc:
            # Held open or still being written by another program: try again next look.
            counts["waiting"] += 1
            log.info("folder import: a file could not be read yet (%s)", type(exc).__name__)
            continue
        _move(path, watch / "processed" / period)
        counts["imported"] += 1
    if any(counts.values()):
        log.info("folder import: %s", counts)
    return counts


def folder_import_handler(watch: Path, upload_dir: Path) -> Handler:
    async def handle(
        payload: dict[str, Any], sm: async_sessionmaker[AsyncSession]
    ) -> dict[str, Any]:
        return await scan(sm, watch, upload_dir, now=datetime.fromisoformat(payload["now"]))

    return handle
