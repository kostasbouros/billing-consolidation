"""Load test (Phase 8 acceptance): twelve months at the real files' size meet the speed targets.

The fixture files are scaled up SCALE times (about 17,700 invoice devices, 24,000 AX lines and
19,600 units, the size of the real November set) by repeating their data rows with each key
given a numeric suffix, so copies never collide. Twelve months (2025-12 to 2026-11) are
uploaded, confirmed, run and published in turn, through the API, on a database that fills up as
it goes. Targets (plan section 9.2): the three files of a month import in under 60 s, a run
takes under 2 minutes.

Slow, local, no cost: `uv run pytest -m load tests/api` (needs docker compose up -d postgres).
"""

import asyncio
import calendar
import time
from io import BytesIO
from pathlib import Path
from typing import Any

import openpyxl
import pytest
from sqlalchemy import select

from app.db import jobs
from app.db.exports import EXPORT_JOB, export_handler
from app.db.imports import IMPORT_JOB, import_handler
from app.db.models import Job
from app.db.run_job import run_handler
from app.db.runs import RUN_JOB
from tests.api.portal import NOW, Portal
from tests.api.test_upload_api import XLSX, _open

pytestmark = pytest.mark.load

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SCALE = 105
MONTHS = ["2025-12"] + [f"2026-{m:02d}" for m in range(1, 12)]
IMPORT_TARGET_S = 60
RUN_TARGET_S = 120
REMOVAL_TARGET_S = 10  # over this, removing would have to become a background job
# Columns (1-based) given the copy's suffix: keys, plus the AX line number, so that the
# de-duplication on (Συμφωνία, Αρ.Γρ.) keeps every copy.
SUFFIXED = {"invoice_3dt.xlsx": (3,), "ax.xlsx": (9, 14), "unit_listing.xlsx": (5,)}
HEADER_ROW = {"invoice_3dt.xlsx": 1, "ax.xlsx": 1, "unit_listing.xlsx": 4}


def _scaled(name: str, *, sheet_title: str | None = None, scale: int = SCALE) -> bytes:
    source = openpyxl.load_workbook(FIXTURES / name, read_only=True)
    out = openpyxl.Workbook(write_only=True)
    for sheet in source.worksheets:
        target = out.create_sheet(sheet_title or sheet.title)
        rows = list(sheet.iter_rows(values_only=True))
        head, data = rows[: HEADER_ROW[name]], rows[HEADER_ROW[name] :]
        for row in head:
            target.append(row)
        for copy in range(scale):
            for row in data:
                cells = list(row)
                for col in SUFFIXED[name]:
                    value = cells[col - 1]
                    if isinstance(value, int):
                        cells[col - 1] = value * 1000 + copy
                    elif value not in (None, ""):
                        cells[col - 1] = f"{value}{copy:03d}"
                target.append(cells)
    buffer = BytesIO()
    out.save(buffer)
    return buffer.getvalue()


def _titled(book_bytes: bytes, title: str) -> bytes:
    book = openpyxl.load_workbook(BytesIO(book_bytes))
    book.properties.title = title
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def _invoice_title(period: str) -> str:
    year, month = (int(p) for p in period.split("-"))
    return f"{calendar.month_name[month]} {year}"


def _timed_jobs(portal: Portal) -> dict[str, float]:
    """Run the queued jobs; seconds spent per job kind."""
    handlers = {
        IMPORT_JOB: import_handler(portal.upload_dir),
        RUN_JOB: run_handler(),
        EXPORT_JOB: export_handler(portal.upload_dir),
    }
    spent: dict[str, float] = {}

    async def drain() -> None:
        while True:
            async with portal.sm() as db:
                kind = await db.scalar(
                    select(Job.kind)
                    .where(Job.status == "queued")
                    .order_by(Job.run_after, Job.id)
                    .limit(1)
                )
            started = time.perf_counter()
            if not await jobs.process_one(portal.sm, handlers, "load", now=NOW, rand=lambda: 0.0):
                return
            spent[str(kind)] = spent.get(str(kind), 0.0) + time.perf_counter() - started

    asyncio.run(drain())
    return spent


def _upload(portal: Portal, period: str, files: list[tuple[str, bytes]]) -> list[int]:
    with portal.client("billing_manager") as c:
        response = c.post(
            "/api/v1/imports",
            data={"period": period},
            files=[("files", (n, b, XLSX)) for n, b in files],
        )
        assert response.status_code == 202, response.text
        return [b["batch_id"] for b in response.json()["batches"]]


def test_twelve_months_at_real_size_meet_the_targets(portal: Portal) -> None:
    ax = _scaled("ax.xlsx")
    units = _scaled("unit_listing.xlsx")
    report: list[dict[str, Any]] = []
    for period in MONTHS:
        _open(portal, period)
        files = [
            (
                f"invoice_{period}.xlsx",
                _scaled("invoice_3dt.xlsx", sheet_title=_invoice_title(period)),
            )
        ]
        # Same AX and unit rows each month; a different file name and title make the bytes differ.
        files += [
            (f"ax_{period}.xlsx", _titled(ax, period)),
            (f"units_{period}.xlsx", _titled(units, period)),
        ]
        batch_ids = _upload(portal, period, files)
        imported = _timed_jobs(portal).get(IMPORT_JOB, 0.0)
        with portal.client("billing_manager") as c:
            for batch_id in batch_ids:
                assert c.post(f"/api/v1/imports/{batch_id}/confirm").status_code == 200
            response = c.post("/api/v1/runs", json={"period": period})
            assert response.status_code == 202, response.text
            run_id = response.json()["run_id"]
            ran = _timed_jobs(portal).get(RUN_JOB, 0.0)
            assert c.post(f"/api/v1/runs/{run_id}/publish").status_code == 200
            started = time.perf_counter()
            assert c.get("/api/v1/trends").status_code == 200
            trends_s = time.perf_counter() - started
        report.append({"period": period, "import_s": imported, "run_s": ran, "trends_s": trends_s})
        print(report[-1])  # noqa: T201 - the timings are the point of this test

    devices = portal.query(
        "SELECT count(*) FROM recon.device_result d JOIN recon.recon_run r ON r.id = d.run_id "
        "WHERE r.period = '2026-11-01'"
    )[0][0]
    assert devices > 17_000, devices
    assert max(r["import_s"] for r in report) < IMPORT_TARGET_S, report
    assert max(r["run_s"] for r in report) < RUN_TARGET_S, report


def test_a_rule_on_a_region_keeps_a_run_at_real_size_within_the_target(portal: Portal) -> None:
    """Such a rule reconciles twice (ADR 0018). The same month, without the rule and with it."""
    period = MONTHS[-1]
    _open(portal, period)
    names = ("invoice_3dt.xlsx", "ax.xlsx", "unit_listing.xlsx")
    batch_ids = _upload(portal, period, [(n, _scaled(n)) for n in names])
    _timed_jobs(portal)
    spent: dict[str, float] = {}
    with portal.client("billing_manager") as c:
        d = c.post("/api/v1/distributors", json={"name": "A", "region": "Cyprus"}).json()["id"]
        c.put(f"/api/v1/imports/{batch_ids[0]}/distributor", json={"distributor_id": d})
        for batch_id in batch_ids:
            assert c.post(f"/api/v1/imports/{batch_id}/confirm").status_code == 200
        for what in ("without", "with"):
            if what == "with":
                condition = {"field": "distributor_region", "op": "is", "value": "Cyprus"}
                rule = {"category": "own", "own_category": "cy", "conditions": [condition]}
                kept = c.get("/api/v1/rules").json()["rules"]
                body = {
                    "base_version": 1,
                    "note": "region",
                    "categories": [{"key": "cy", "name_el": "Κύπρος", "name_en": "Cyprus"}],
                    "rules": [*kept, rule | {"applies_to": "td_only"}],
                }
                assert c.post("/api/v1/rules", json=body).status_code == 201
            assert c.post("/api/v1/runs", json={"period": period}).status_code == 202
            spent[what] = _timed_jobs(portal)[RUN_JOB]
    moved = portal.query(
        "SELECT run_id, count(*) FILTER (WHERE outcome = 'own_category') "
        "FROM recon.device_result GROUP BY run_id ORDER BY run_id"
    )
    print(moved, spent)  # noqa: T201 - the timings are the point of this test
    assert moved[0][1] == 0 and moved[1][1] > 0
    assert max(spent.values()) < RUN_TARGET_S, spent


def test_removing_a_file_and_a_month_at_real_size_is_quick(portal: Portal) -> None:
    ax, units = _scaled("ax.xlsx"), _scaled("unit_listing.xlsx", scale=134)
    ids: dict[str, list[int]] = {}
    for period in MONTHS[-2:]:
        _open(portal, period)
        ids[period] = _upload(
            portal,
            period,
            [
                (
                    f"i_{period}.xlsx",
                    _scaled("invoice_3dt.xlsx", sheet_title=_invoice_title(period)),
                ),
                (f"a_{period}.xlsx", _titled(ax, period)),
                (f"u_{period}.xlsx", _titled(units, period)),
            ],
        )
        _timed_jobs(portal)
        with portal.client("billing_manager") as c:
            for batch_id in ids[period]:
                assert c.post(f"/api/v1/imports/{batch_id}/confirm").status_code == 200
            run_id = c.post("/api/v1/runs", json={"period": period}).json()["run_id"]
            _timed_jobs(portal)
            assert c.post(f"/api/v1/runs/{run_id}/publish").status_code == 200
    rows = portal.query("SELECT count(*) FROM staging.unit_snapshot_row")[0][0]
    spent: dict[str, float] = {}
    last, earlier = MONTHS[-1], MONTHS[-2]
    with portal.client("billing_manager") as c:
        for what, path in (
            ("ask", f"/api/v1/periods/{last}/removal"),
            ("month", f"/api/v1/periods/{last}"),
            ("file", f"/api/v1/imports/{ids[earlier][1]}"),
        ):
            started = time.perf_counter()
            response = c.get(path) if what == "ask" else c.delete(path)
            spent[what] = time.perf_counter() - started
            assert response.status_code in (200, 204), response.text
    print(rows, spent)  # noqa: T201 - the timings are the point of this test
    assert max(spent.values()) < REMOVAL_TARGET_S, spent
