"""Audit rows for the monthly pipeline (phase-5 spec; imports, runs and exports added by the
owner's decision of 2026-12-22): open, upload, confirm, supersede, run, publish, lock, unlock and
export each leave one row in the same transaction; a refused request leaves none."""

from pathlib import Path
from typing import Any

from tests.api.portal import Portal
from tests.api.test_publish_lock_api import _ran
from tests.api.test_review_api import NOVEMBER, _invoice, _load
from tests.api.test_upload_api import _open


def actions(rows: list[dict[str, Any]]) -> list[tuple[str, str]]:
    return [(r["action"], r["entity"]) for r in rows]


def test_the_monthly_pipeline_leaves_one_row_per_step(portal: Portal) -> None:
    bm, analyst = portal.user_ids["billing_manager"], portal.user_ids["analyst"]
    start = len(portal.audit())
    run_id = _ran(portal)
    with portal.client("billing_manager") as c:
        mark = len(portal.audit())
        assert c.post(f"/api/v1/runs/{run_id}/publish").status_code == 200
        assert c.post("/api/v1/periods/2026-11/lock").status_code == 200
        export = c.post(f"/api/v1/runs/{run_id}/exports", json={"format": "xlsx"})
        assert export.status_code == 202, export.text
    with portal.client("administrator") as c:
        unlock_mark = len(portal.audit())
        assert c.post("/api/v1/periods/2026-11/unlock").status_code == 200

    def no_auth(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [r for r in rows if not r["action"].startswith("auth.")]

    setup = no_auth(portal.audit()[start:mark])
    assert actions(setup) == [
        ("period.open", "period"),
        ("import.upload", "import_batch"),
        ("import.upload", "import_batch"),
        ("import.upload", "import_batch"),
        ("import.confirm", "import_batch"),
        ("import.confirm", "import_batch"),
        ("import.confirm", "import_batch"),
        ("run.create", "run"),
    ]
    opened, upload, confirm, run = setup[0], setup[1], setup[4], setup[7]
    assert (opened["actor_id"], opened["after"]["period"]) == (bm, "2026-11-01")
    assert upload["after"]["original_filename"] == "invoice_3dt.xlsx"
    assert upload["after"]["uploaded_by"] == bm
    assert (confirm["before"]["status"], confirm["after"]["status"]) == ("needs_review", "ready")
    assert (run["actor_id"], run["entity_id"]) == (analyst, str(run_id))
    assert run["after"]["status"] == "queued"
    assert "totals" not in run["after"]

    publish, lock, exported = no_auth(portal.audit()[mark:unlock_mark])
    assert (publish["action"], publish["entity_id"]) == ("run.publish", str(run_id))
    assert (publish["before"]["status"], publish["after"]["status"]) == ("succeeded", "published")
    assert "totals" not in publish["after"] and "integrity_failures" not in publish["after"]
    assert (lock["action"], lock["entity"]) == ("period.lock", "period")
    assert (lock["before"]["status"], lock["after"]["status"]) == ("open", "locked")
    assert lock["after"]["locked_by"] == bm
    assert (exported["action"], exported["entity"]) == ("export.create", "job")
    assert exported["after"]["payload"]["run_id"] == run_id
    assert exported["after"]["payload"]["format"] == "xlsx"

    (unlock,) = no_auth(portal.audit()[unlock_mark:])
    assert (unlock["action"], unlock["actor_id"]) == (
        "period.unlock",
        portal.user_ids["administrator"],
    )
    assert (unlock["before"]["status"], unlock["after"]["status"]) == ("locked", "open")


def test_supersede_is_audited(portal: Portal, tmp_path: Path) -> None:
    _open(portal)
    with portal.client("billing_manager") as c:
        old = _load(c, portal, _invoice(tmp_path, "November 2026", NOVEMBER), "2026-11")
        assert c.post(f"/api/v1/imports/{old}/confirm").status_code == 200
        new = _load(c, portal, Path("tests/fixtures/invoice_3dt.xlsx").resolve(), "2026-11")
        mark = len(portal.audit())
        assert c.post(f"/api/v1/imports/{old}/supersede", json={"by": new}).status_code == 200

    (row,) = portal.audit()[mark:]
    assert (row["action"], row["entity_id"]) == ("import.supersede", str(old))
    assert (row["before"]["status"], row["after"]["status"]) == ("ready", "superseded")
    assert row["after"]["superseded_by"] == new


def test_refused_pipeline_requests_leave_no_row(portal: Portal) -> None:
    _open(portal)
    with portal.client("billing_manager") as c:
        mark = len(portal.audit())
        assert c.post("/api/v1/periods", json={"period": "2026-11"}).status_code == 409
        assert c.post("/api/v1/periods/2026-11/lock").status_code == 409
        assert c.post("/api/v1/periods/2026-11/unlock").status_code == 403
        assert c.post("/api/v1/imports/999999/confirm").status_code == 404
        assert c.post("/api/v1/runs", json={"period": "2026-11"}).status_code == 409
        assert c.post("/api/v1/runs/999999/publish").status_code == 404

    assert portal.audit()[mark:] == []
