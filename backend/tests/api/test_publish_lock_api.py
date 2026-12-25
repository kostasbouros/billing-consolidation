"""Publishing a run, and locking and unlocking its month (Phase 4 spec).

The period_kpi values are typed by hand from tests/fixtures/EXPECTED.md, section "Phase 4".
"""

from decimal import Decimal

from fastapi.testclient import TestClient
from httpx2 import Response

from tests.api.portal import Portal
from tests.api.test_pipeline import _confirmed
from tests.api.test_upload_api import THREE, _files, _open

KPI_COLUMNS = (
    "td_units, ax_units, matched, td_only, ax_only, routes, templates, standby, once,"
    " name_matched, ended_line_still_invoiced, probable_swaps, td_only_name_match,"
    " ax_only_name_match, td_only_silent_90d, ax_vehicles_without_serial, customers_ok,"
    " customers_gap, customers_routes, match_pct"
)
FIXTURE_KPIS = (
    157,
    116,
    97,
    22,
    12,
    6,
    3,
    6,
    2,
    8,
    13,
    14,
    0,
    0,
    2,
    8,
    64,
    19,
    2,
    Decimal("66.88"),
)


def _ran(portal: Portal, *, upload: bool = True) -> int:
    """Start a run of 2026-11 and run its job; returns the run id."""
    if upload:
        _open(portal)
        _confirmed(portal, _files(*THREE))
    with portal.client("analyst") as c:
        response = c.post("/api/v1/runs", json={"period": "2026-11"})
    assert response.status_code == 202, response.text
    portal.run_jobs()
    return int(response.json()["run_id"])


def _publish(c: TestClient, run_id: int) -> Response:
    response: Response = c.post(f"/api/v1/runs/{run_id}/publish")
    return response


def _status(portal: Portal, run_id: int) -> str:
    ((status,),) = portal.query("SELECT status FROM recon.recon_run WHERE id = :r", r=run_id)
    return str(status)


def test_publishing_writes_the_months_kpis(portal: Portal) -> None:
    run_id = _ran(portal)
    with portal.client("billing_manager") as c:
        response = _publish(c, run_id)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "published"
    assert body["published_by"] == portal.user_ids["billing_manager"]
    assert body["published_at"] is not None
    rows = portal.query(
        f"SELECT period, run_id, {KPI_COLUMNS} FROM recon.period_kpi"  # noqa: S608
    )
    assert len(rows) == 1
    assert str(rows[0][0]) == "2026-11-01"
    assert rows[0][1] == run_id
    assert rows[0][2:] == FIXTURE_KPIS


def test_publishing_a_second_run_unpublishes_the_first(portal: Portal) -> None:
    first = _ran(portal)
    second = _ran(portal, upload=False)
    with portal.client("billing_manager") as c:
        assert _publish(c, first).status_code == 200
        assert _publish(c, second).status_code == 200
    assert (_status(portal, first), _status(portal, second)) == ("succeeded", "published")
    assert portal.query("SELECT run_id FROM recon.period_kpi") == [(second,)]


def test_publishing_replaces_a_history_loaded_month(portal: Portal) -> None:
    run_id = _ran(portal)
    portal.query(
        "INSERT INTO recon.period_kpi (period, td_units) VALUES ('2026-11-01', 1) RETURNING id"
    )
    with portal.client("billing_manager") as c:
        assert _publish(c, run_id).status_code == 200
    assert portal.query("SELECT run_id, td_units FROM recon.period_kpi") == [(run_id, 157)]


def test_only_a_succeeded_run_with_integrity_ok_can_be_published(portal: Portal) -> None:
    run_id = _ran(portal)
    with portal.client("billing_manager") as c:
        portal.query("UPDATE recon.recon_run SET integrity_ok = false RETURNING id")
        assert _publish(c, run_id).status_code == 409
        portal.query("UPDATE recon.recon_run SET status = 'failed' RETURNING id")
        assert _publish(c, run_id).status_code == 409
        assert _publish(c, 999_999).status_code == 404
    with portal.client("analyst") as c:
        assert _publish(c, run_id).status_code == 403
    assert portal.query("SELECT count(*) FROM recon.period_kpi") == [(0,)]


def test_lock_needs_a_published_run_and_unlock_is_administrator_only(portal: Portal) -> None:
    run_id = _ran(portal)
    with portal.client("billing_manager") as c:
        assert c.post("/api/v1/periods/2026-11/lock").status_code == 409
        assert _publish(c, run_id).status_code == 200
        locked = c.post("/api/v1/periods/2026-11/lock")
        assert locked.status_code == 200
        assert locked.json()["status"] == "locked"
        assert c.post("/api/v1/periods/2026-11/lock").status_code == 409  # already locked
        assert c.post("/api/v1/periods/2026-11/unlock").status_code == 403
        assert c.post("/api/v1/periods/2026-12/lock").status_code == 404
    ((by,),) = portal.query("SELECT locked_by FROM core.period")
    assert by == portal.user_ids["billing_manager"]
    with portal.client("administrator") as c:
        unlocked = c.post("/api/v1/periods/2026-11/unlock")
        assert unlocked.status_code == 200
        assert unlocked.json()["status"] == "open"
        assert c.post("/api/v1/periods/2026-11/unlock").status_code == 409  # not locked
    assert portal.query("SELECT locked_by, locked_at FROM core.period") == [(None, None)]


def test_a_locked_month_refuses_changes(portal: Portal) -> None:
    run_id = _ran(portal)
    ((invoice,),) = portal.query(
        "SELECT id FROM staging.import_batch WHERE source_type = 'invoice_3dt'"
    )
    with portal.client("billing_manager") as c:
        assert _publish(c, run_id).status_code == 200
        assert c.post("/api/v1/periods/2026-11/lock").status_code == 200
        portal.query(
            "UPDATE staging.import_batch SET status = 'needs_review' WHERE id = :b RETURNING id",
            b=invoice,
        )
        refused = {
            "upload": c.post(
                "/api/v1/imports", data={"period": "2026-11"}, files=_files("invoice_3dt.xlsx")
            ),
            "confirm": c.post(f"/api/v1/imports/{invoice}/confirm"),
            "run": c.post("/api/v1/runs", json={"period": "2026-11"}),
            "publish": _publish(c, run_id),
        }
        portal.query(
            "UPDATE staging.import_batch SET status = 'ready' WHERE id = :b RETURNING id",
            b=invoice,
        )
        refused["supersede"] = c.post(
            f"/api/v1/imports/{invoice}/supersede", json={"by": invoice + 1}
        )
    assert {name: r.status_code for name, r in refused.items()} == dict.fromkeys(refused, 409)
    assert "locked" in refused["supersede"].json()["title"]
    assert "locked" in refused["publish"].json()["title"]
