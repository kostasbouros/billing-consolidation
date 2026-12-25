"""The run job (Phase 4 spec): engine fed from staging, results written in one transaction.

Expected counts are typed by hand from tests/fixtures/EXPECTED.md, section "Phase 2".
"""

import asyncio
import logging

import pytest

from app.db.run_job import run_handler
from tests.api.portal import Portal
from tests.api.test_pipeline import _confirmed
from tests.api.test_upload_api import THREE, _files, _open


def _started(portal: Portal) -> int:
    _open(portal)
    _confirmed(portal, _files(*THREE))
    with portal.client("analyst") as c:
        response = c.post("/api/v1/runs", json={"period": "2026-11"})
    assert response.status_code == 202, response.text
    return int(response.json()["run_id"])


def _counts(portal: Portal, run_id: int, where: str) -> dict[str, int]:
    rows = portal.query(
        f"SELECT outcome, count(*) FROM recon.device_result WHERE run_id = :r AND {where}"  # noqa: S608
        " GROUP BY outcome",
        r=run_id,
    )
    return dict(rows)


def _row_counts(portal: Portal, run_id: int) -> tuple[int, ...]:
    tables = ("device_result", "customer_result", "active_unit_finding", "billing_overdue_line")
    return tuple(
        portal.query(f"SELECT count(*) FROM recon.{t} WHERE run_id = :r", r=run_id)[0][0]  # noqa: S608
        for t in tables
    )


def test_a_run_on_the_fixtures_gives_the_golden_outcomes(portal: Portal) -> None:
    run_id = _started(portal)
    assert portal.run_jobs() == 1

    ((status, integrity_ok, finished),) = portal.query(
        "SELECT status, integrity_ok, finished_at IS NOT NULL FROM recon.recon_run WHERE id = :r",
        r=run_id,
    )
    assert (status, integrity_ok, finished) == ("succeeded", True, True)
    assert _counts(portal, run_id, "on_invoice") == {
        "matched_id": 97,
        "ended_line_still_invoiced": 13,
        "routes": 6,
        "template": 3,
        "standby": 6,
        "once": 2,
        "matched_vehicle": 8,
        "unexplained": 22,
        "inactive_not_billed": 12,
    }
    assert _counts(portal, run_id, "on_ax") == {
        "matched_id": 97,
        "matched_vehicle": 7,
        "ax_only": 12,
    }
    assert portal.query(
        "SELECT count(*) FROM recon.device_result WHERE run_id = :r AND probable_swap", r=run_id
    ) == [(14,)]
    assert portal.query(
        "SELECT finding, count(*) FROM recon.active_unit_finding WHERE run_id = :r"
        " GROUP BY finding",
        r=run_id,
    ) == [("g4s_internal", 9)]
    assert portal.query(
        "SELECT count(*) FROM recon.billing_overdue_line WHERE run_id = :r", r=run_id
    ) == [(0,)]
    assert portal.query(
        "SELECT count(*) FROM recon.device_result WHERE run_id = :r AND customer_id IS NOT NULL",
        r=run_id,
    ) == [(0,)]

    with portal.client("analyst") as c:
        totals = c.get(f"/api/v1/runs/{run_id}").json()["totals"]
    # Both sides joined: 169 + 116 - 97 devices on both. 12 of the 169 are in no figure.
    assert (totals["devices"], totals["td_devices"], totals["ax_devices"]) == (188, 157, 116)
    assert totals["probable_swaps"] == 14


def test_a_job_run_again_leaves_one_set_of_rows(portal: Portal) -> None:
    run_id = _started(portal)
    portal.run_jobs()
    first = _row_counts(portal, run_id)

    async def again() -> None:
        await run_handler()({"run_id": run_id}, portal.sm)

    asyncio.run(again())  # already succeeded: nothing to do
    assert _row_counts(portal, run_id) == first

    # A worker that died after writing: the run is still marked running.
    portal.query(
        "UPDATE recon.recon_run SET status = 'running' WHERE id = :r RETURNING id", r=run_id
    )
    asyncio.run(again())
    assert _row_counts(portal, run_id) == first
    assert portal.query("SELECT status FROM recon.recon_run WHERE id = :r", r=run_id) == [
        ("succeeded",)
    ]


def test_an_engine_error_fails_the_run_with_the_error_type_only(
    portal: Portal, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(**_: object) -> None:
        raise ValueError("cell 359876543210987")

    monkeypatch.setattr("app.db.run_job.reconcile", broken)
    run_id = _started(portal)
    portal.run_jobs()

    assert portal.query("SELECT status FROM recon.recon_run WHERE id = :r", r=run_id) == [
        ("failed",)
    ]
    ((job_status, error),) = portal.query(
        "SELECT status, last_error FROM core.job WHERE kind = 'recon_run'"
    )
    assert job_status == "failed"
    assert "ValueError" in error
    assert "359876543210987" not in error
    assert _row_counts(portal, run_id) == (0, 0, 0, 0)


def test_no_device_key_name_or_sim_is_logged_at_info_or_above(
    portal: Portal, caplog: pytest.LogCaptureFixture
) -> None:
    run_id = _started(portal)
    with caplog.at_level(logging.INFO):
        portal.run_jobs()
    text = "\n".join(r.getMessage() for r in caplog.records if r.levelno >= logging.INFO)
    assert f"run {run_id}" in text  # the job does log, so the check below means something
    values = portal.query(
        "SELECT device_key, td_company, td_unit_name, sim FROM recon.device_result"
        " WHERE run_id = :r",
        r=run_id,
    )
    leaked = {v for row in values for v in row if v and len(v) >= 5 and v in text}
    assert leaked == set()
