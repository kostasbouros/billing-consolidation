"""Whole pipeline on the fixtures (Phase 3 spec): upload, import, confirm, then build the
engine's inputs from staging. The load must lose nothing the engine needs."""

import asyncio
import csv
from collections import Counter
from pathlib import Path

from app.db.engine_inputs import ax_from_batches, invoice_from_batch, units_from_batch
from app.imports.ax import AxFile
from app.imports.invoice import InvoiceFile
from app.imports.parse import parse_file
from app.imports.units import UnitListing
from app.imports.workbook import read_workbook
from app.recon.engine import Outcome, reconcile
from app.recon.period import Period
from app.recon.rules import DEFAULT_RULES_DIR, load_rule_files
from tests.api.portal import Portal
from tests.api.test_upload_api import FIXTURES, THREE, _files, _open, _upload

NOV = Period.parse("2026-11")


def _confirmed(
    portal: Portal, files: list[tuple[str, tuple[str, bytes, str]]], **form: str
) -> list[int]:
    with portal.client("billing_manager") as c:
        ids = [b["batch_id"] for b in _upload(c, files, **form).json()["batches"]]
        portal.run_jobs()
        for batch_id in ids:
            assert c.post(f"/api/v1/imports/{batch_id}/confirm").status_code == 200
    return ids


def _from_staging(
    portal: Portal, invoice: int, ax: list[int], units: int
) -> tuple[InvoiceFile, AxFile, UnitListing]:
    async def go() -> tuple[InvoiceFile, AxFile, UnitListing]:
        async with portal.sm() as db:
            return (
                await invoice_from_batch(db, invoice),
                await ax_from_batches(db, ax),
                await units_from_batch(db, units),
            )

    return asyncio.run(go())


def test_the_engine_fed_from_staging_gives_the_golden_totals(portal: Portal) -> None:
    _open(portal)
    invoice_id, ax_id, units_id = _confirmed(portal, _files(*THREE))
    invoice, ax, units = _from_staging(portal, invoice_id, [ax_id], units_id)

    parsed = [parse_file(FIXTURES / name) for name in THREE]
    assert isinstance(parsed[0], InvoiceFile) and isinstance(parsed[1], AxFile)
    assert isinstance(parsed[2], UnitListing)
    assert invoice.period == "2026-11"
    assert invoice.lines == parsed[0].lines
    assert ax.lines == parsed[1].lines
    assert (units.snapshot_at, units.units) == (parsed[2].snapshot_at, parsed[2].units)

    rules = load_rule_files(DEFAULT_RULES_DIR)
    from_staging = reconcile(invoices=[invoice], ax=ax, units=units, rules=rules, period=NOV)
    from_files = reconcile(
        invoices=[parsed[0]], ax=parsed[1], units=parsed[2], rules=rules, period=NOV
    )
    assert from_staging.devices == from_files.devices
    assert from_staging.customers == from_files.customers
    assert from_staging.active_units == from_files.active_units
    # Hand-counted in tests/fixtures/EXPECTED.md (Phase 2).
    on_invoice = Counter(d.outcome for d in from_staging.devices if d.on_invoice)
    assert on_invoice[Outcome.MATCHED_ID] == 97
    assert sum(on_invoice.values()) == 169


def test_two_ax_files_with_the_same_lines_keep_the_first_loaded(
    portal: Portal, tmp_path: Path
) -> None:
    # Sheet 41 as a CSV, then the whole workbook: its sheet-41 lines are the same lines.
    sheet41 = next(s for s in read_workbook(FIXTURES / "ax.xlsx") if s.name == "41")
    path = tmp_path / "ax41.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        for row in sheet41.rows:
            writer.writerow(["" if v is None else str(v) for v in row])
    _open(portal)
    (csv_id,) = _confirmed(
        portal, [("files", ("ax41.csv", path.read_bytes(), "text/csv"))], ax_entity="41"
    )
    (xlsx_id,) = _confirmed(portal, _files("ax.xlsx"))

    async def go() -> AxFile:
        async with portal.sm() as db:
            return await ax_from_batches(db, [xlsx_id, csv_id])  # order given does not matter

    ax = asyncio.run(go())
    # 130 lines of sheet 41 from the CSV, the 103 of sheet 49 from the workbook.
    assert len(ax.lines) == 233
    assert Counter(line.ax_entity for line in ax.lines) == {"41": 130, "49": 103}
    dropped = [i for i in ax.issues if i.code == "ax_duplicate_line"]
    assert len(dropped) == 130
