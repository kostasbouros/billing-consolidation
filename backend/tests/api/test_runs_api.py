"""POST /runs and GET /runs (Phase 4 spec): a run takes the month's ready batches."""

from datetime import date
from typing import Any

from fastapi.testclient import TestClient
from httpx2 import Response

from tests.api.portal import Portal
from tests.api.test_pipeline import _confirmed
from tests.api.test_upload_api import THREE, _files, _open

NOV = date(2026, 11, 1)


def _start(c: TestClient, period: str = "2026-11", key: str | None = None) -> Response:
    headers = {"Idempotency-Key": key} if key else {}
    response: Response = c.post("/api/v1/runs", json={"period": period}, headers=headers)
    return response


def _fake_batch(portal: Portal, source: str, status: str, period: date = NOV) -> int:
    """A batch row with no staged lines; enough for choosing a run's inputs."""
    ((batch_id,),) = portal.query(
        "INSERT INTO staging.import_batch"
        " (period, original_filename, sha256, size_bytes, source_type, status)"
        " VALUES (:p, 'x.xlsx', md5(random()::text), 1, :s, :st) RETURNING id",
        p=period,
        s=source,
        st=status,
    )
    return int(batch_id)


def _run(c: TestClient, run_id: int) -> dict[str, Any]:
    response = c.get(f"/api/v1/runs/{run_id}")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def test_a_run_records_exactly_the_ready_batches_of_the_month(portal: Portal) -> None:
    _open(portal)
    _open(portal, "2026-10")
    invoice, ax, units = _confirmed(portal, _files(*THREE))
    _fake_batch(portal, "invoice_3dt", "needs_review")
    _fake_batch(portal, "ax", "superseded")
    _fake_batch(portal, "ax", "ready", period=date(2026, 10, 1))
    _fake_batch(portal, "unit_listing", "failed")

    with portal.client("analyst") as c:
        response = _start(c)
        assert response.status_code == 202, response.text
        run = _run(c, response.json()["run_id"])
        job = c.get(f"/api/v1/jobs/{response.json()['job_id']}").json()

    assert run["period"] == "2026-11"
    assert run["status"] == "queued"
    assert (run["td_batch_ids"], run["ax_batch_ids"], run["unit_batch_id"]) == (
        [invoice],
        [ax],
        units,
    )
    assert run["rule_set_id"] is not None
    assert run["engine_version"]
    assert run["started_by"] == portal.user_ids["analyst"]
    assert (job["kind"], job["status"]) == ("recon_run", "queued")


def test_the_newest_unit_listing_by_snapshot_time_is_taken(portal: Portal) -> None:
    _open(portal)
    _, _, units = _confirmed(portal, _files(*THREE))
    older = _fake_batch(portal, "unit_listing", "ready")
    portal.query(
        "UPDATE staging.import_batch SET snapshot_at = (SELECT snapshot_at - interval '1 day'"
        " FROM staging.import_batch WHERE id = :u) WHERE id = :o RETURNING id",
        u=units,
        o=older,
    )
    with portal.client("analyst") as c:
        run = _run(c, _start(c).json()["run_id"])
    assert run["unit_batch_id"] == units


def test_a_missing_source_gives_409_naming_it(portal: Portal) -> None:
    _open(portal)
    _confirmed(portal, _files("invoice_3dt.xlsx", "unit_listing.xlsx"))
    with portal.client("analyst") as c:
        response = _start(c)
    assert response.status_code == 409
    assert response.json()["missing"] == ["ax"]


def test_a_month_not_open_or_locked_refuses_a_run(portal: Portal) -> None:
    with portal.client("analyst") as c:
        assert _start(c).status_code == 409
    _open(portal)
    _confirmed(portal, _files(*THREE))
    portal.query("UPDATE core.period SET status = 'locked' RETURNING id")
    with portal.client("analyst") as c:
        response = _start(c)
    assert response.status_code == 409
    assert "locked" in response.json()["title"]


def test_one_queued_run_per_month(portal: Portal) -> None:
    _open(portal)
    _confirmed(portal, _files(*THREE))
    with portal.client("analyst") as c:
        first = _start(c).json()["run_id"]
        response = _start(c)
    assert response.status_code == 409
    assert response.json()["run_id"] == first


def test_the_same_idempotency_key_replays_the_first_answer(portal: Portal) -> None:
    _open(portal)
    _confirmed(portal, _files(*THREE))
    with portal.client("analyst") as c:
        first = _start(c, key="k1")
        again = _start(c, key="k1")
        other = _start(c, "2026-12", key="k1")
    assert again.status_code == 202
    assert again.json() == first.json()
    assert portal.query("SELECT count(*) FROM recon.recon_run") == [(1,)]
    assert other.status_code == 422


def test_viewer_and_auditor_see_published_runs_only(portal: Portal) -> None:
    _open(portal)
    _confirmed(portal, _files(*THREE))
    with portal.client("analyst") as c:
        run_id = _start(c).json()["run_id"]
        assert [r["id"] for r in c.get("/api/v1/runs?period=2026-11").json()["items"]] == [run_id]
    for role in ("viewer", "auditor"):
        with portal.client(role) as c:
            assert c.get(f"/api/v1/runs/{run_id}").status_code == 404
            assert c.get("/api/v1/runs?period=2026-11").json()["items"] == []
            assert _start(c).status_code == 403

    portal.query("UPDATE recon.recon_run SET status = 'published' RETURNING id")
    with portal.client("viewer") as c:
        assert _run(c, run_id)["status"] == "published"
        assert [r["id"] for r in c.get("/api/v1/runs").json()["items"]] == [run_id]


def test_runs_are_listed_newest_first_in_pages(portal: Portal) -> None:
    _open(portal)
    _confirmed(portal, _files(*THREE))
    with portal.client("analyst") as c:
        ids = []
        for _ in range(3):
            ids.append(_start(c).json()["run_id"])
            portal.query("UPDATE recon.recon_run SET status = 'failed' RETURNING id")
        first = c.get("/api/v1/runs?limit=2").json()
        second = c.get(f"/api/v1/runs?limit=2&cursor={first['next_cursor']}").json()
        assert c.get("/api/v1/runs/999999").status_code == 404
    assert [r["id"] for r in first["items"] + second["items"]] == ids[::-1]
    assert second["next_cursor"] is None
