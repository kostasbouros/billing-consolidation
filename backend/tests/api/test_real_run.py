"""The real November 2026 files imported, confirmed, run and published through the API
(Phase 4 spec, item 12).

Owner's machine only: `uv run pytest -m real_data tests/api/test_real_run.py -s`, with the
compose Postgres running. Expected values are the owner's totals in
tests/real_data/real_recon_2026-11.json (README section 5); never from the engine.
"""

import json
import time

import pytest

from tests.api.portal import Portal
from tests.api.test_real_pipeline import _load
from tests.api.test_upload_api import _open
from tests.real_data.test_real_files import real_file
from tests.real_data.test_real_recon import EXPECTED

pytestmark = pytest.mark.real_data

RUN_TARGET_S = 60.0


def test_november_end_to_end_matches_the_owners_totals(portal: Portal) -> None:
    # Without the owner's totals the run is still timed and integrity-checked; only the
    # comparison with their numbers is left out (tests/real_data/README.md section 5).
    expected = json.loads(EXPECTED.read_text(encoding="utf-8")) if EXPECTED.exists() else {}
    if not expected:
        print(f"\n{EXPECTED.name} not supplied: totals are not compared")
    _open(portal)
    batches = [
        _load(portal, real_file(pattern))[0]
        for pattern in (
            "Mobility Invoice_27032*.xlsx",
            "12.Συμφωνίες 14-12-2026*.xlsx",
            "Mobility Units - 26_11_2026*.xlsx",
        )
    ]
    with portal.client("billing_manager") as c:
        for batch_id in batches:
            assert c.post(f"/api/v1/imports/{batch_id}/confirm").status_code == 200
        started = c.post("/api/v1/runs", json={"period": "2026-11"})
        assert started.status_code == 202, started.text
        run_id = started.json()["run_id"]

        start = time.perf_counter()
        assert portal.run_jobs() == 1
        took = time.perf_counter() - start
        print(f"\nrun job: {took:.1f} s against the {RUN_TARGET_S:.0f} s target")

        run = c.get(f"/api/v1/runs/{run_id}").json()
        assert run["status"] == "succeeded"
        assert run["integrity_ok"], run["integrity_failures"]
        for section in ("td_outcomes", "ax_outcomes"):
            if section in expected:
                assert run["totals"][section] == expected[section], section
        published = c.post(f"/api/v1/runs/{run_id}/publish")
        assert published.status_code == 200, published.text
    assert took < RUN_TARGET_S
