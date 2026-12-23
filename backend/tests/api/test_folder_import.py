"""Scheduled import from a shared folder (Phase 10 spec).

IMPORT_WATCH_DIR/<YYYY-MM>/<file> is imported as an upload for that month, or
IMPORT_WATCH_DIR/<YYYY-MM>/<41|49>/<file> for an AX CSV that needs its business line. An
imported file moves to processed/<YYYY-MM>/, a refused one to failed/<YYYY-MM>/ with a .txt
beside it saying why. A file changed in the last minute may still be copying, so it waits.
Confirming stays a person's job.
"""

import asyncio
import os
import shutil
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from app.folder_import import scan
from tests.api.portal import NOW, Portal
from tests.api.test_upload_api import FIXTURES, THREE, _open

OLD = (NOW - timedelta(minutes=5)).timestamp()


def _drop(watch: Path, relative: str, fixture: str, *, mtime: float = OLD) -> Path:
    path = watch / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FIXTURES / fixture, path)
    os.utime(path, (mtime, mtime))
    return path


def _scan(portal: Portal, watch: Path) -> dict[str, int]:
    return asyncio.run(scan(portal.sm, watch, portal.upload_dir, now=NOW))


def test_files_in_a_month_folder_become_batches_and_move_to_processed(
    portal: Portal, tmp_path: Path
) -> None:
    _open(portal)
    watch = tmp_path / "watch"
    for name in THREE:
        _drop(watch, f"2026-11/{name}", name)

    assert _scan(portal, watch) == {"imported": 3, "failed": 0, "waiting": 0}

    rows = portal.query(
        "SELECT original_filename, uploaded_by, status FROM staging.import_batch ORDER BY id"
    )
    assert sorted(r[0] for r in rows) == sorted(THREE)
    assert {(r[1], r[2]) for r in rows} == {(None, "uploaded")}
    assert sorted(p.name for p in (watch / "processed" / "2026-11").iterdir()) == sorted(THREE)
    assert not (watch / "2026-11" / THREE[0]).exists()
    assert portal.run_jobs() == 3  # the import jobs were queued with the batches
    uploads = [a for a in portal.audit() if a["action"] == "import.upload"]
    assert [(a["actor_id"], a["user_agent"]) for a in uploads] == [(None, "folder-import")] * 3


def test_a_file_still_being_copied_waits(portal: Portal, tmp_path: Path) -> None:
    _open(portal)
    watch = tmp_path / "watch"
    fresh = _drop(
        watch, "2026-11/ax.xlsx", "ax.xlsx", mtime=(NOW - timedelta(seconds=30)).timestamp()
    )

    assert _scan(portal, watch) == {"imported": 0, "failed": 0, "waiting": 1}
    assert fresh.exists()


def test_a_refused_file_moves_to_failed_with_the_reason(portal: Portal, tmp_path: Path) -> None:
    watch = tmp_path / "watch"
    _drop(watch, "2026-11/ax.xlsx", "ax.xlsx")  # the month is not open yet
    _drop(watch, "2026-11/notes.txt", "EXPECTED.md")

    assert _scan(portal, watch) == {"imported": 0, "failed": 2, "waiting": 0}

    failed = watch / "failed" / "2026-11"
    assert "not open" in (failed / "ax.xlsx.txt").read_text(encoding="utf-8")
    assert ".xlsx and .csv" in (failed / "notes.txt.txt").read_text(encoding="utf-8")
    assert (failed / "ax.xlsx").exists()
    assert portal.query("SELECT count(*) FROM staging.import_batch") == [(0,)]


def test_a_file_already_imported_is_refused(portal: Portal, tmp_path: Path) -> None:
    _open(portal)
    watch = tmp_path / "watch"
    _drop(watch, "2026-11/ax.xlsx", "ax.xlsx")
    _scan(portal, watch)
    _drop(watch, "2026-11/ax-again.xlsx", "ax.xlsx")

    assert _scan(portal, watch) == {"imported": 0, "failed": 1, "waiting": 0}
    reason = (watch / "failed" / "2026-11" / "ax-again.xlsx.txt").read_text(encoding="utf-8")
    assert "already imported" in reason


def test_a_business_line_folder_sets_the_ax_entity(portal: Portal, tmp_path: Path) -> None:
    _open(portal)
    watch = tmp_path / "watch"
    _drop(watch, "2026-11/41/ax.xlsx", "ax.xlsx")

    assert _scan(portal, watch)["imported"] == 1
    assert portal.query("SELECT ax_entity FROM staging.import_batch") == [("41",)]
    assert (watch / "processed" / "2026-11" / "ax.xlsx").exists()


def test_folders_that_are_not_months_are_left_alone(portal: Portal, tmp_path: Path) -> None:
    watch = tmp_path / "watch"
    stray = _drop(watch, "misc/ax.xlsx", "ax.xlsx")

    assert _scan(portal, watch) == {"imported": 0, "failed": 0, "waiting": 0}
    assert stray.exists()


def test_windows_and_editor_clutter_is_left_alone(portal: Portal, tmp_path: Path) -> None:
    _open(portal)
    watch = tmp_path / "watch"
    clutter = ["Thumbs.db", "desktop.ini", "~$ax.xlsx", ".ax.xlsx.Xy12Ab"]
    for name in clutter:
        _drop(watch, f"2026-11/{name}", "ax.xlsx")
    _drop(watch, "2026-11/ax.xlsx", "ax.xlsx")

    assert _scan(portal, watch) == {"imported": 1, "failed": 0, "waiting": 0}

    assert sorted(p.name for p in (watch / "2026-11").iterdir()) == sorted(clutter)
    assert not (watch / "failed").exists()


def test_a_file_that_cannot_be_read_waits_and_the_others_still_import(
    portal: Portal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.folder_import as folder_import
    from app.api.v1.imports import save_upload as real

    def locked(source: Any, name: str, *args: Any) -> Any:
        if name == THREE[0]:  # held open by another program, as Excel does on Windows
            raise PermissionError(13, "in use")
        return real(source, name, *args)

    monkeypatch.setattr(folder_import, "save_upload", locked)
    _open(portal)
    watch = tmp_path / "watch"
    for name in THREE:
        _drop(watch, f"2026-11/{name}", name)

    assert _scan(portal, watch) == {"imported": 2, "failed": 0, "waiting": 1}

    assert (watch / "2026-11" / THREE[0]).exists()
    assert not (watch / "failed").exists()


def test_a_refused_file_is_logged_without_its_name(
    portal: Portal, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    watch = tmp_path / "watch"
    _drop(watch, "2026-11/ACME Hellas invoice.xlsx", "ax.xlsx")  # the month is not open yet

    with caplog.at_level("INFO", logger="app.folder_import"):
        assert _scan(portal, watch)["failed"] == 1

    assert caplog.records
    assert "ACME" not in caplog.text
