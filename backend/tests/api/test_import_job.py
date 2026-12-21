"""Import job: detect, parse, check, then COPY into staging in one transaction (Phase 3 spec).

Expected counts are the hand-counted ones in tests/fixtures/expected_counts.json.
"""

import asyncio
import hashlib
import json
import shutil
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.imports import import_handler, stored_path
from app.db.jobs import PermanentJobError
from app.db.models import ImportBatch, ImportIssue, Period
from app.imports.keys import device_key
from tests.unit.imports.xlsx import INVOICE_HEADER, write_xlsx

FIXTURES = Path(__file__).parents[1] / "fixtures"
EXPECTED = json.loads((FIXTURES / "expected_counts.json").read_text(encoding="utf-8"))
NOV = date(2026, 11, 1)


def _run[T](url: str, work: Callable[[async_sessionmaker[AsyncSession]], Awaitable[T]]) -> T:
    async def go() -> T:
        engine = create_async_engine(url)
        try:
            return await work(async_sessionmaker(engine, expire_on_commit=False))
        finally:
            await engine.dispose()

    return asyncio.run(go())


def _store(upload_dir: Path, source: Path) -> tuple[str, int]:
    data = source.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    target = stored_path(upload_dir, sha, source.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    return sha, len(data)


async def _new_batch(
    sm: async_sessionmaker[AsyncSession],
    upload_dir: Path,
    source: Path,
    *,
    period: date = NOV,
    ax_entity: str | None = None,
) -> int:
    """What the upload endpoint does: store the file under its SHA-256 and add a batch."""
    sha, size = await asyncio.to_thread(_store, upload_dir, source)
    async with sm.begin() as db:
        if await db.scalar(select(Period.id).where(Period.period == period)) is None:
            db.add(Period(period=period))
        batch = ImportBatch(
            period=period,
            original_filename=source.name,
            sha256=sha,
            size_bytes=size,
            ax_entity=ax_entity,
        )
        db.add(batch)
        await db.flush()
        return batch.id


async def _import(
    sm: async_sessionmaker[AsyncSession], upload_dir: Path, source: Path, **kw: Any
) -> int:
    batch_id = await _new_batch(sm, upload_dir, source, **kw)
    await import_handler(upload_dir)({"batch_id": batch_id}, sm)
    return batch_id


async def _scalar(sm: async_sessionmaker[AsyncSession], sql: str, **params: Any) -> Any:
    async with sm() as db:
        return await db.scalar(text(sql), params)


async def _batch(sm: async_sessionmaker[AsyncSession], batch_id: int) -> ImportBatch:
    async with sm() as db:
        batch = await db.get(ImportBatch, batch_id)
        assert batch is not None
        return batch


async def _issues(sm: async_sessionmaker[AsyncSession], batch_id: int) -> list[ImportIssue]:
    async with sm() as db:
        rows = await db.scalars(select(ImportIssue).where(ImportIssue.batch_id == batch_id))
        return list(rows)


def test_the_fixture_invoice_loads_with_its_hand_counted_numbers(
    db_url: str, tmp_path: Path
) -> None:
    async def work(sm: async_sessionmaker[AsyncSession]) -> dict[str, Any]:
        batch_id = await _import(sm, tmp_path, FIXTURES / "invoice_3dt.xlsx")
        where = "FROM staging.td_invoice_line WHERE batch_id = :b"
        return {
            "batch": await _batch(sm, batch_id),
            "rows": await _scalar(sm, f"SELECT count(*) {where}", b=batch_id),
            "blank": await _scalar(sm, f"SELECT count(*) {where} AND imei IS NULL", b=batch_id),
            "devices": await _scalar(sm, f"SELECT count(DISTINCT device_key) {where}", b=batch_id),
            "periods": await _scalar(sm, f"SELECT array_agg(DISTINCT period) {where}", b=batch_id),
        }

    got = _run(db_url, work)
    expected = EXPECTED["invoice"]
    batch = got["batch"]
    assert (batch.status, batch.source_type) == ("needs_review", "invoice_3dt")
    assert (batch.row_count, batch.rejected_count) == (expected["data_rows"], 0)
    assert (batch.detected_period, batch.sheet_names, batch.header_row) == (
        NOV,
        [expected["sheet"]],
        1,
    )
    assert got["rows"] == expected["data_rows"]
    assert got["blank"] == expected["blank_imei_rows"]
    assert got["devices"] == expected["unique_normalised_imeis"]
    assert got["periods"] == [NOV]


def test_the_fixture_ax_file_loads_every_sheet(db_url: str, tmp_path: Path) -> None:
    async def work(sm: async_sessionmaker[AsyncSession]) -> tuple[ImportBatch, dict[str, int]]:
        batch_id = await _import(sm, tmp_path, FIXTURES / "ax.xlsx")
        async with sm() as db:
            rows = await db.execute(
                text(
                    "SELECT ax_entity, count(*) FROM staging.ax_agreement_line "
                    "WHERE batch_id = :b GROUP BY ax_entity"
                ),
                {"b": batch_id},
            )
            per_sheet: dict[str, int] = {entity: n for entity, n in rows}
        return await _batch(sm, batch_id), per_sheet

    batch, per_sheet = _run(db_url, work)
    sheets = EXPECTED["ax"]["per_sheet"]
    assert per_sheet == {name: sheets[name]["data_rows"] for name in ("41", "49")}
    assert (batch.source_type, batch.sheet_names) == ("ax", ["41", "49"])
    assert (batch.row_count, batch.rejected_count) == (233, 0)  # no duplicate pairs (0)


def test_the_fixture_unit_listing_loads_with_its_snapshot(db_url: str, tmp_path: Path) -> None:
    async def work(sm: async_sessionmaker[AsyncSession]) -> dict[str, Any]:
        batch_id = await _import(sm, tmp_path, FIXTURES / "unit_listing.xlsx")
        where = "FROM staging.unit_snapshot_row WHERE batch_id = :b"
        return {
            "batch": await _batch(sm, batch_id),
            "rows": await _scalar(sm, f"SELECT count(*) {where}", b=batch_id),
            "blank": await _scalar(
                sm, f"SELECT count(*) {where} AND device_key IS NULL", b=batch_id
            ),
            "ids": await _scalar(sm, f"SELECT count(DISTINCT device_key) {where}", b=batch_id),
        }

    got = _run(db_url, work)
    expected = EXPECTED["unit_listing"]
    # 26/11/2026 11:02 at GMT+02:00 is 09:02 UTC.
    assert got["batch"].snapshot_at == datetime(2026, 11, 26, 9, 2, tzinfo=UTC)
    assert (got["batch"].header_row, got["rows"]) == (4, expected["data_rows"])
    assert got["blank"] == expected["blank_identifier_rows"]
    assert got["ids"] == expected["unique_normalised_identifiers"]


def test_keys_are_stored_as_text_and_match_the_key_function(db_url: str, tmp_path: Path) -> None:
    async def work(sm: async_sessionmaker[AsyncSession]) -> list[tuple[str | None, str | None]]:
        batch_id = await _import(sm, tmp_path, FIXTURES / "invoice_3dt.xlsx")
        async with sm() as db:
            rows = await db.execute(
                text("SELECT imei, device_key FROM staging.td_invoice_line WHERE batch_id = :b"),
                {"b": batch_id},
            )
            return [(imei, key) for imei, key in rows]

    rows = _run(db_url, work)
    assert all((imei is None) == (key is None) for imei, key in rows)
    assert all(key == device_key(imei) for imei, key in rows if imei is not None)


def test_running_the_job_twice_loads_the_rows_once(db_url: str, tmp_path: Path) -> None:
    async def work(sm: async_sessionmaker[AsyncSession]) -> int:
        batch_id = await _import(sm, tmp_path, FIXTURES / "invoice_3dt.xlsx")
        await import_handler(tmp_path)({"batch_id": batch_id}, sm)
        return int(
            await _scalar(
                sm, "SELECT count(*) FROM staging.td_invoice_line WHERE batch_id = :b", b=batch_id
            )
        )

    assert _run(db_url, work) == EXPECTED["invoice"]["data_rows"]


def test_a_renamed_column_fails_the_batch_with_an_issue_naming_it(
    db_url: str, tmp_path: Path
) -> None:
    source = write_xlsx(
        tmp_path / "renamed.xlsx",
        {"November 2026": [[("Company name" if h == "Company" else h) for h in INVOICE_HEADER]]},
    )

    async def work(sm: async_sessionmaker[AsyncSession]) -> tuple[ImportBatch, list[ImportIssue]]:
        batch_id = await _new_batch(sm, tmp_path / "store", source)
        with pytest.raises(PermanentJobError):
            await import_handler(tmp_path / "store")({"batch_id": batch_id}, sm)
        return await _batch(sm, batch_id), await _issues(sm, batch_id)

    batch, issues = _run(db_url, work)
    assert batch.status == "failed"
    (issue,) = [i for i in issues if i.severity == "error"]
    assert issue.code == "missing_columns"
    assert "'Company'" in issue.message


def test_an_invoice_uploaded_for_another_period_fails(db_url: str, tmp_path: Path) -> None:
    async def work(sm: async_sessionmaker[AsyncSession]) -> tuple[ImportBatch, list[str], int]:
        batch_id = await _new_batch(
            sm, tmp_path, FIXTURES / "invoice_3dt.xlsx", period=date(2026, 10, 1)
        )
        with pytest.raises(PermanentJobError):
            await import_handler(tmp_path)({"batch_id": batch_id}, sm)
        async with sm() as db:
            loaded = await db.scalar(
                select(func.count()).select_from(text("staging.td_invoice_line"))
            )
        codes = [i.code for i in await _issues(sm, batch_id)]
        return await _batch(sm, batch_id), codes, int(loaded or 0)

    batch, codes, loaded = _run(db_url, work)
    assert (batch.status, codes, loaded) == ("failed", ["period_mismatch"], 0)


def test_an_unknown_file_keeps_no_cell_text_in_its_issue(db_url: str, tmp_path: Path) -> None:
    # The first row of an unknown file may be data (an IMEI), not a header.
    source = write_xlsx(tmp_path / "data.xlsx", {"S": [["356938035643809", "ACME"]]})

    async def work(sm: async_sessionmaker[AsyncSession]) -> list[ImportIssue]:
        batch_id = await _new_batch(sm, tmp_path / "store", source)
        with pytest.raises(PermanentJobError) as caught:
            await import_handler(tmp_path / "store")({"batch_id": batch_id}, sm)
        assert "356938035643809" not in str(caught.value)
        return await _issues(sm, batch_id)

    (issue,) = _run(db_url, work)
    assert issue.code == "unknown_source"
    assert "356938035643809" not in issue.message and "ACME" not in issue.message
