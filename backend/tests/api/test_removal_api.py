"""Removing a file and deleting a month (ADR 0009).

The fixture month is 2026-11: three files, one run. Figures compared after loading a month again
are the portal's own from the first run, whose golden values other tests pin.
"""

from datetime import date
from typing import Any

import pytest

from tests.api.portal import Portal
from tests.api.test_cases_api import _cases, _publish
from tests.api.test_compare_history import _run
from tests.api.test_publish_lock_api import _ran
from tests.api.test_upload_api import THREE, _files, _open

NOV, DEC = date(2026, 11, 1), date(2026, 12, 1)
NOTHING_LEFT = (
    "staging.import_batch",
    "staging.import_issue",
    "staging.td_invoice_line",
    "staging.ax_agreement_line",
    "staging.unit_snapshot_row",
    "recon.recon_run",
    "recon.device_result",
    "recon.customer_result",
    "recon.active_unit_finding",
    "recon.billing_overdue_line",
    "recon.period_kpi",
)


def _count(portal: Portal, table: str) -> int:
    return int(portal.query(f"SELECT count(*) FROM {table}")[0][0])  # noqa: S608 - fixed names


def _batch(portal: Portal, source: str) -> int:
    ((batch_id,),) = portal.query(
        "SELECT id FROM staging.import_batch WHERE source_type = :s", s=source
    )
    return int(batch_id)


def _fake_batch(portal: Portal, period: date, status: str, sha: str, name: str = "x.xlsx") -> int:
    ((batch_id,),) = portal.query(
        "INSERT INTO staging.import_batch (source_type, period, original_filename, sha256,"
        " size_bytes, status) VALUES ('ax', :p, :n, :h, 1, :s) RETURNING id",
        p=period,
        n=name,
        h=sha,
        s=status,
    )
    portal.upload_dir.mkdir(parents=True, exist_ok=True)
    (portal.upload_dir / f"{sha}.xlsx").write_bytes(b"x")
    return int(batch_id)


def _uses(portal: Portal, run_id: int, batch_id: int) -> None:
    portal.query(
        "UPDATE recon.recon_run SET ax_batch_ids = ARRAY[CAST(:b AS bigint)] WHERE id = :r"
        " RETURNING id",
        b=batch_id,
        r=run_id,
    )


def _delete(portal: Portal, url: str, expect: int = 200, role: str = "billing_manager") -> Any:
    with portal.client(role) as c:
        response = c.delete(f"/api/v1{url}")
    assert response.status_code == expect, response.text
    return response.json()


def _impact(portal: Portal, url: str, expect: int = 200) -> Any:
    with portal.client("billing_manager") as c:
        response = c.get(f"/api/v1{url}/removal")
    assert response.status_code == expect, response.text
    return response.json()


def _stored(portal: Portal) -> list[str]:
    return sorted(p.name for p in portal.upload_dir.rglob("*") if p.is_file())


def _export(portal: Portal, run_id: int) -> int:
    with portal.client("billing_manager") as c:
        response = c.post(f"/api/v1/runs/{run_id}/exports", json={"format": "xlsx"})
    assert response.status_code == 202, response.text
    portal.run_jobs()
    return int(response.json()["export_id"])


def test_removing_a_file_nothing_used_takes_only_that_file(portal: Portal) -> None:
    keep = _run(portal, NOV, [("D1", "matched_id", "C1")], {})
    unused = _fake_batch(portal, NOV, "needs_review", "a" * 64)
    other = _fake_batch(portal, NOV, "ready", "b" * 64)
    _uses(portal, keep, other)

    assert _impact(portal, f"/imports/{unused}") == {
        "files": 1,
        "runs": 0,
        "exports": 0,
        "cases": 0,
        "unpublished": [],
        "trends": [],
    }
    assert _delete(portal, f"/imports/{unused}")["files"] == 1

    assert portal.query("SELECT id FROM staging.import_batch") == [(other,)]
    assert portal.query("SELECT id FROM recon.recon_run") == [(keep,)]
    assert _stored(portal) == ["b" * 64 + ".xlsx"]


def test_removing_a_used_file_takes_its_runs_exports_and_the_months_figures(
    portal: Portal,
) -> None:
    run_id = _ran(portal)
    second = _ran(portal, upload=False)
    _publish(portal, run_id)
    export_id = _export(portal, run_id)
    cases = _count(portal, "core.review_case")
    assert cases > 0
    units = _batch(portal, "unit_listing")

    impact = _impact(portal, f"/imports/{units}")
    assert impact == {
        "files": 1,
        "runs": 2,
        "exports": 1,
        "cases": cases,
        "unpublished": ["2026-11"],
        "trends": ["2026-11"],
    }
    assert _delete(portal, f"/imports/{units}") == impact

    assert second != run_id
    assert _count(portal, "recon.recon_run") == 0
    assert _count(portal, "recon.device_result") == 0
    assert _count(portal, "recon.period_kpi") == 0
    assert _count(portal, "staging.unit_snapshot_row") == 0
    assert _count(portal, "staging.import_batch") == 2  # the invoice and the agreements stay
    assert _count(portal, "staging.ax_agreement_line") == 233
    assert len(_stored(portal)) == 2
    with portal.client("billing_manager") as c:
        assert c.get(f"/api/v1/exports/{export_id}").status_code == 404
    # Every case is kept, waiting for new data of that month.
    assert _count(portal, "core.review_case") == cases
    assert portal.query(
        "SELECT count(*) FROM core.review_case_period WHERE run_id IS NULL AND period = :p", p=NOV
    ) == [(cases,)]


def test_removing_a_file_only_an_unpublished_run_used_keeps_the_published_figures(
    portal: Portal,
) -> None:
    published = _run(portal, NOV, [("D1", "unexplained", "C1")], {})
    _publish(portal, published)
    later = _run(portal, NOV, [("D1", "matched_id", "C1")], {})
    batch = _fake_batch(portal, NOV, "ready", "a" * 64)
    _uses(portal, later, batch)

    impact = _delete(portal, f"/imports/{batch}")

    assert (impact["runs"], impact["cases"]) == (1, 0)
    assert (impact["unpublished"], impact["trends"]) == ([], [])
    assert portal.query("SELECT id, status FROM recon.recon_run") == [(published, "published")]
    assert portal.query("SELECT run_id FROM recon.period_kpi") == [(published,)]
    assert portal.query("SELECT run_id FROM core.review_case_period") == [(published,)]


def test_removing_a_replacement_does_not_bring_the_older_file_back(portal: Portal) -> None:
    portal.query("INSERT INTO core.period (period) VALUES (:p) RETURNING id", p=NOV)
    old = _fake_batch(portal, NOV, "ready", "a" * 64)
    new = _fake_batch(portal, NOV, "ready", "b" * 64)
    portal.query(
        "UPDATE staging.import_batch SET status = 'superseded', superseded_by = :n WHERE id = :o"
        " RETURNING id",
        n=new,
        o=old,
    )
    _delete(portal, f"/imports/{new}")
    assert portal.query("SELECT id, status, superseded_by FROM staging.import_batch") == [
        (old, "superseded", None)
    ]


def test_a_failed_file_that_shares_its_bytes_leaves_the_stored_original(portal: Portal) -> None:
    portal.query("INSERT INTO core.period (period) VALUES (:p) RETURNING id", p=NOV)
    failed = _fake_batch(portal, NOV, "failed", "a" * 64)
    _fake_batch(portal, NOV, "ready", "a" * 64)
    _delete(portal, f"/imports/{failed}")
    assert _stored(portal) == ["a" * 64 + ".xlsx"]


def test_the_same_file_can_be_uploaded_again_after_it_is_removed(portal: Portal) -> None:
    _open(portal)
    with portal.client("billing_manager") as c:
        first = c.post(
            "/api/v1/imports", data={"period": "2026-11"}, files=_files("unit_listing.xlsx")
        )
        portal.run_jobs()
        batch_id = first.json()["batches"][0]["batch_id"]
        assert c.delete(f"/api/v1/imports/{batch_id}").status_code == 200
        again = c.post(
            "/api/v1/imports", data={"period": "2026-11"}, files=_files("unit_listing.xlsx")
        )
        assert again.status_code == 202, again.text
        portal.run_jobs()
        new_id = again.json()["batches"][0]["batch_id"]
        assert c.get(f"/api/v1/imports/{new_id}").json()["status"] == "needs_review"
        assert c.get(f"/api/v1/imports/{new_id}/download").status_code == 200


def _snapshot(portal: Portal, run_id: int) -> dict[str, Any]:
    """Every figure of a run, without the ids and times that differ between two runs."""
    skip = {"id", "run_id", "created_at", "updated_at", "ax_line_id"}
    out: dict[str, Any] = {}
    for table in (
        "device_result",
        "customer_result",
        "active_unit_finding",
        "billing_overdue_line",
        "period_kpi",
    ):
        rows = portal.query(
            f"SELECT to_jsonb(t) FROM recon.{table} t WHERE run_id = :r",  # noqa: S608
            r=run_id,
        )
        out[table] = sorted(
            repr(sorted((k, v) for k, v in row.items() if k not in skip)) for (row,) in rows
        )
    out["totals"] = portal.query("SELECT totals FROM recon.recon_run WHERE id = :r", r=run_id)
    return out


def test_deleting_a_month_and_loading_it_again_gives_every_figure_again(portal: Portal) -> None:
    first = _ran(portal)
    _publish(portal, first)
    _export(portal, first)
    before, cases_before = _snapshot(portal, first), _cases(portal)
    assert len(before["device_result"]) > 100

    impact = _impact(portal, "/periods/2026-11")
    assert impact == {
        "files": 3,
        "runs": 1,
        "exports": 1,
        "cases": len(cases_before),
        "unpublished": ["2026-11"],
        "trends": ["2026-11"],
    }
    assert _delete(portal, "/periods/2026-11") == impact
    for table in (*NOTHING_LEFT, "core.period"):
        assert _count(portal, table) == 0, table
    assert _stored(portal) == []
    assert _cases(portal) == cases_before

    second = _ran(portal)
    _publish(portal, second)
    assert _snapshot(portal, second) == before
    assert _cases(portal) == cases_before  # relinked, and no second case for any device
    assert portal.query("SELECT DISTINCT run_id FROM core.review_case_period") == [(second,)]


def test_deleting_one_month_leaves_the_other(portal: Portal) -> None:
    nov = _run(portal, NOV, [("D1", "unexplained", "C1")], {})
    dec = _run(portal, DEC, [("D1", "unexplained", "C1")], {})
    _publish(portal, nov)
    _publish(portal, dec)
    nov_file = _fake_batch(portal, NOV, "ready", "a" * 64)
    dec_file = _fake_batch(portal, DEC, "ready", "b" * 64)
    _uses(portal, nov, nov_file)
    _uses(portal, dec, dec_file)

    _delete(portal, "/periods/2026-11")

    assert portal.query("SELECT period FROM core.period") == [(DEC,)]
    assert portal.query("SELECT id FROM staging.import_batch") == [(dec_file,)]
    assert portal.query("SELECT id FROM recon.recon_run") == [(dec,)]
    assert portal.query("SELECT period, run_id FROM recon.period_kpi") == [(DEC, dec)]
    assert portal.query("SELECT period, run_id FROM core.review_case_period ORDER BY period") == [
        (NOV, None),
        (DEC, dec),
    ]
    assert _stored(portal) == ["b" * 64 + ".xlsx"]


def test_a_months_history_figures_without_a_run_go_with_the_month(portal: Portal) -> None:
    portal.query("INSERT INTO core.period (period) VALUES (:p) RETURNING id", p=NOV)
    portal.query(
        "INSERT INTO recon.period_kpi (period, td_units) VALUES (:p, 5) RETURNING id", p=NOV
    )
    impact = _delete(portal, "/periods/2026-11")
    assert (impact["files"], impact["unpublished"], impact["trends"]) == (0, [], ["2026-11"])
    assert _count(portal, "recon.period_kpi") == 0


def test_the_ai_summary_goes_with_the_published_run(portal: Portal) -> None:
    run_id = _run(portal, NOV, [("D1", "matched_id", "C1")], {})
    _publish(portal, run_id)
    for period in ("2026-11", "2026-12"):
        portal.query(
            "INSERT INTO core.job (kind, payload, status, result) VALUES ('ai_summary',"
            " jsonb_build_object('period', CAST(:p AS text), 'lang', 'en'), 'succeeded', '{}')"
            " RETURNING id",
            p=period,
        )
    batch = _fake_batch(portal, NOV, "ready", "a" * 64)
    _uses(portal, run_id, batch)
    _delete(portal, f"/imports/{batch}")
    assert portal.query("SELECT payload ->> 'period' FROM core.job WHERE kind = 'ai_summary'") == [
        ("2026-12",)
    ]


def _waiting(portal: Portal) -> None:
    """November with D1, D2 and D3 unexplained is published, then deleted; someone took D2."""
    run_id = _run(portal, NOV, [(k, "unexplained", "C1") for k in ("D1", "D2", "D3")], {})
    _publish(portal, run_id)
    with portal.client("analyst") as c:
        listed = {x["subject_key"]: x["id"] for x in c.get("/api/v1/cases").json()["items"]}
        note = c.post(f"/api/v1/cases/{listed['D2']}/notes", json={"body": "Asked the reseller"})
        assert note.status_code == 201
        assert c.post(
            f"/api/v1/cases/{listed['D1']}/notes", json={"body": "Serial is wrong"}
        ).is_success
    _delete(portal, "/periods/2026-11")


def test_a_kept_case_waits_for_new_data(portal: Portal) -> None:
    _waiting(portal)
    with portal.client("analyst") as c:
        d1 = c.get("/api/v1/cases").json()["items"][0]
        detail = c.get(f"/api/v1/cases/{d1['id']}").json()
    assert (d1["periods"], d1["waiting"]) == (["2026-11-01"], ["2026-11-01"])
    assert detail["history"] == [{"period": "2026-11-01", "run_id": None, "outcome": "unexplained"}]
    assert (detail["seen_in_period"], detail["device"]) == (None, None)


def test_publishing_new_data_relinks_drops_or_leaves_each_kept_case(portal: Portal) -> None:
    _waiting(portal)
    # D1 is still unexplained; D2 (noted) and D3 (untouched) are matched now.
    again = _run(
        portal,
        NOV,
        [("D1", "unexplained", "C1"), ("D2", "matched_id", "C1"), ("D3", "matched_id", "C1")],
        {},
    )
    _publish(portal, again)
    assert _cases(portal) == {"D1": [NOV], "D2": [None]}
    with portal.client("analyst") as c:
        items = {x["subject_key"]: x for x in c.get("/api/v1/cases").json()["items"]}
        notes = c.get(f"/api/v1/cases/{items['D1']['id']}").json()["notes"]
    assert [n["body"] for n in notes] == ["Serial is wrong"]
    assert (items["D1"]["waiting"], items["D2"]["state"]) == ([], "open")


@pytest.mark.parametrize("target", ["file", "month"])
def test_a_locked_month_refuses_until_it_is_unlocked(portal: Portal, target: str) -> None:
    run_id = _run(portal, NOV, [("D1", "matched_id", "C1")], {})
    batch = _fake_batch(portal, NOV, "ready", "a" * 64)
    _uses(portal, run_id, batch)
    _publish(portal, run_id)
    url = f"/imports/{batch}" if target == "file" else "/periods/2026-11"
    with portal.client("billing_manager") as c:
        assert c.post("/api/v1/periods/2026-11/lock").status_code == 200
    assert "locked" in _impact(portal, url, 409)["title"]
    assert "locked" in _delete(portal, url, 409)["title"]
    assert "locked" in _delete(portal, url, 409, role="administrator")["title"]
    assert _count(portal, "recon.recon_run") == 1
    with portal.client("administrator") as c:
        assert c.post("/api/v1/periods/2026-11/unlock").status_code == 200
    _delete(portal, url, role="administrator")
    assert _count(portal, "recon.recon_run") == 0


def test_a_file_a_locked_months_run_used_is_refused(portal: Portal) -> None:
    dec = _run(portal, DEC, [("D1", "matched_id", "C1")], {})
    portal.query("INSERT INTO core.period (period) VALUES (:p) RETURNING id", p=NOV)
    batch = _fake_batch(portal, NOV, "ready", "a" * 64)
    _uses(portal, dec, batch)
    portal.query("UPDATE core.period SET status = 'locked' WHERE period = :p RETURNING id", p=DEC)
    for url in (f"/imports/{batch}", "/periods/2026-11"):
        assert "2026-12" in _delete(portal, url, 409)["title"]


@pytest.mark.parametrize("kind", ["import_batch", "recon_run", "export"])
@pytest.mark.parametrize("status", ["queued", "running"])
def test_work_in_progress_refuses(portal: Portal, kind: str, status: str) -> None:
    run_id = _run(portal, NOV, [("D1", "matched_id", "C1")], {})
    target = _fake_batch(portal, NOV, "ready", "a" * 64)
    other = _fake_batch(portal, NOV, "uploaded", "b" * 64)
    key, value = ("batch_id", other) if kind == "import_batch" else ("run_id", run_id)
    ((job,),) = portal.query(
        "INSERT INTO core.job (kind, status, payload) VALUES (:k, :s,"
        " jsonb_build_object(CAST(:f AS text), CAST(:v AS bigint), 'file', 'f', 'format', 'csv'))"
        " RETURNING id",
        k=kind,
        s=status,
        f=key,
        v=value,
    )
    for url in (f"/imports/{target}", "/periods/2026-11"):
        assert "Wait" in _impact(portal, url, 409)["title"]
        assert "Wait" in _delete(portal, url, 409)["title"]
    portal.query("UPDATE core.job SET status = 'failed' WHERE id = :j RETURNING id", j=job)
    _delete(portal, "/periods/2026-11")


def test_only_managers_and_administrators_may_remove(portal: Portal) -> None:
    portal.query("INSERT INTO core.period (period) VALUES (:p) RETURNING id", p=NOV)
    batch = _fake_batch(portal, NOV, "ready", "a" * 64)
    for role in ("analyst", "viewer", "operations", "auditor"):
        _delete(portal, f"/imports/{batch}", 403, role)
        _delete(portal, "/periods/2026-11", 403, role)
    assert _count(portal, "staging.import_batch") == 1
    _delete(portal, f"/imports/{batch}", role="billing_manager")
    _delete(portal, "/periods/2026-11", role="administrator")


def test_what_does_not_exist_is_404(portal: Portal) -> None:
    for url in ("/imports/999", "/periods/2026-11"):
        _impact(portal, url, 404)
        _delete(portal, url, 404)


def test_a_delete_that_fails_changes_nothing(
    portal: Portal, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.db import audit

    _open(portal)
    with portal.client("billing_manager") as c:
        c.post("/api/v1/imports", data={"period": "2026-11"}, files=_files(*THREE))
    portal.run_jobs()
    files = _stored(portal)

    async def broken(*_: object, **__: object) -> None:
        raise RuntimeError("the audit row could not be written")

    # Sign in first: signing in writes an audit row too.
    with portal.client("billing_manager") as c:
        monkeypatch.setattr(audit, "record", broken)
        with pytest.raises(RuntimeError):
            c.delete("/api/v1/periods/2026-11")
    assert _count(portal, "staging.import_batch") == 3
    assert _count(portal, "staging.ax_agreement_line") == 233
    assert _count(portal, "core.period") == 1
    assert _stored(portal) == files


def test_removing_is_audited_with_the_files_name(portal: Portal) -> None:
    portal.query("INSERT INTO core.period (period) VALUES (:p) RETURNING id", p=NOV)
    one = _fake_batch(portal, NOV, "ready", "a" * 64, "units_nov.xlsx")
    two = _fake_batch(portal, NOV, "ready", "b" * 64, "ax_nov.xlsx")
    _delete(portal, f"/imports/{one}")
    row = portal.audit()[-1]
    assert (row["action"], row["entity_id"]) == ("import.remove", str(one))
    assert row["actor_id"] == portal.user_ids["billing_manager"]
    assert row["before"]["original_filename"] == "units_nov.xlsx"
    assert row["after"] == {"runs": 0, "exports": 0, "cases": 0}
    _delete(portal, "/periods/2026-11")
    file_row, month_row = portal.audit()[-2:]
    assert (file_row["action"], file_row["entity_id"]) == ("import.remove", str(two))
    assert file_row["before"]["original_filename"] == "ax_nov.xlsx"
    assert (month_row["action"], month_row["before"]["period"]) == ("period.delete", "2026-11-01")
    assert month_row["after"] == {"files": 1, "runs": 0, "exports": 0, "cases": 0}


def test_what_people_set_by_hand_stays(portal: Portal) -> None:
    run_id = _run(portal, NOV, [("D1", "unexplained", "C1")], {})
    _publish(portal, run_id)
    with portal.client("analyst") as c:
        marked = c.post("/api/v1/device-marks", json={"device_keys": ["D1"], "status": "other"})
        assert marked.status_code == 201, marked.text
    rules = _count(portal, "core.rule")
    dashboards = _count(portal, "core.dashboard")
    _delete(portal, "/periods/2026-11")
    assert portal.query("SELECT device_key, status FROM core.device_mark") == [("D1", "other")]
    assert portal.query("SELECT state FROM core.review_case") == [("resolved",)]
    assert (_count(portal, "core.rule"), _count(portal, "core.dashboard")) == (rules, dashboards)


def test_retention_also_clears_the_links_of_a_removed_month(portal: Portal) -> None:
    from tests.api.test_retention import PURGED_ON, _purge

    _waiting(portal)
    assert _count(portal, "core.review_case_period") == 3
    _purge(portal, PURGED_ON)
    assert _count(portal, "core.review_case_period") == 0
    assert _count(portal, "core.review_case") == 3  # live cases stay, as before
