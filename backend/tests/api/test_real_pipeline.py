"""The real November 2026 files through the whole import pipeline (Phase 3 spec, item 12).

Owner's machine only: `uv run pytest -m real_data tests/api/test_real_pipeline.py`, with
the compose Postgres running. It lives in tests/api for the database fixtures. Expected
values are the owner's counts (tests/real_data/real_counts_2026-11.json), written by hand.
"""

import time
from pathlib import Path

import pytest

from tests.api.portal import Portal
from tests.api.test_upload_api import XLSX, _open, _upload
from tests.real_data.test_real_files import real_file

pytestmark = pytest.mark.real_data

TARGET_S = 60.0


def _load(portal: Portal, path: Path) -> tuple[int, float]:
    """Upload one file and run its import job; returns the batch id and seconds taken."""
    start = time.perf_counter()
    with portal.client("billing_manager") as c:
        response = _upload(c, [("files", (path.name, path.read_bytes(), XLSX))])
    assert response.status_code == 202, response.text
    (batch,) = response.json()["batches"]
    portal.run_jobs()
    took = time.perf_counter() - start
    print(f"\n{path.name}: upload to needs_review in {took:.1f} s")
    return batch["batch_id"], took


def _one(portal: Portal, sql: str, batch_id: int) -> object:
    ((value,),) = portal.query(sql, b=batch_id)
    return value


def test_the_november_files_load_with_the_owners_counts(portal: Portal) -> None:
    _open(portal)
    invoice, t1 = _load(portal, real_file("Mobility Invoice_27032*.xlsx"))
    ax, t2 = _load(portal, real_file("12.Συμφωνίες 14-12-2026*.xlsx"))
    units, t3 = _load(portal, real_file("Mobility Units - 26_11_2026*.xlsx"))
    total = t1 + t2 + t3
    print(f"\nall three: {total:.1f} s against the {TARGET_S:.0f} s target")

    for batch_id in (invoice, ax, units):
        status = _one(portal, "SELECT status FROM staging.import_batch WHERE id = :b", batch_id)
        assert status == "needs_review", batch_id

    count = "SELECT count(*) FROM staging.{} WHERE batch_id = :b"
    keys = "SELECT count(DISTINCT device_key) FROM staging.{} WHERE batch_id = :b"
    assert _one(portal, count.format("td_invoice_line"), invoice) == 30_792
    assert _one(portal, keys.format("td_invoice_line"), invoice) == 17_776

    assert _one(portal, count.format("ax_agreement_line"), ax) == 30_976
    per_sheet = portal.query(
        "SELECT ax_entity, count(*) FROM staging.ax_agreement_line"
        " WHERE batch_id = :b GROUP BY ax_entity ORDER BY ax_entity",
        b=ax,
    )
    assert per_sheet == [("41", 17_207), ("49", 13_769)]
    assert _one(portal, keys.format("ax_agreement_line"), ax) == 18_024

    assert _one(portal, count.format("unit_snapshot_row"), units) == 24_700
    assert _one(portal, keys.format("unit_snapshot_row"), units) == 24_595

    assert total < TARGET_S
