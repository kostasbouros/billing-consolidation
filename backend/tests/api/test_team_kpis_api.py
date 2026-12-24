"""The team KPIs, their lists, the xlsx of a list, the Operations role and the ready-made
dashboards (ADR 0006, addendum of 2026-12-23). Hand values: tests/fixtures/EXPECTED.md, Team KPIs.
"""

import io
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from tests.api.portal import ROLES, Portal
from tests.api.test_publish_lock_api import _publish, _ran
from tests.api.test_widget_data_api import _clone_run, _data, _kpi

SEPTEMBER = date(2026, 9, 1)


@pytest.fixture
def run_id(portal: Portal) -> int:
    return _ran(portal)


def _published(portal: Portal, run_id: int) -> None:
    with portal.client("billing_manager") as c:
        assert _publish(c, run_id).status_code == 200


def _september(portal: Portal, run_id: int) -> None:
    """The month EXPECTED.md builds by hand: 22 unexplained."""
    not_active = "NOT (outcome = 'unexplained' AND unit_status IS NOT DISTINCT FROM 'Active')"
    _clone_run(portal, run_id, SEPTEMBER, "published", not_active)
    ((sept,),) = portal.query(
        "SELECT id FROM recon.recon_run WHERE period = :p AND status = 'published'", p=SEPTEMBER
    )
    routes = portal.query(
        "UPDATE recon.device_result SET outcome = 'unexplained' "
        "WHERE run_id = :r AND outcome = 'routes' RETURNING id",
        r=sept,
    )
    assert len(routes) == 6
    gone = portal.query(
        "UPDATE recon.device_result SET outcome = 'unexplained', device_key = 'GONE-1' WHERE id = "
        "(SELECT min(id) FROM recon.device_result WHERE run_id = :r AND outcome = 'ax_only') "
        "RETURNING id",
        r=sept,
    )
    assert len(gone) == 1


def _rows(c: TestClient, path: str, **params: Any) -> list[dict[str, Any]]:
    """Every row of a paged list, over small pages, as the screen loads them."""
    rows: list[dict[str, Any]] = []
    cursor = None
    while True:
        query = {**params, "limit": 10, **({"cursor": cursor} if cursor else {})}
        response = c.get(path, params=query)
        assert response.status_code == 200, response.text
        body = response.json()
        rows += body["items"]
        cursor = body["next_cursor"]
        if not cursor:
            return rows


def _list(c: TestClient, run_id: int, name: str, **filters: str) -> list[dict[str, Any]]:
    return _rows(c, f"/api/v1/runs/{run_id}/devices", list=name, **filters)


def _value(c: TestClient, run_id: int, kpi: str, **filters: str) -> dict[str, Any]:
    (result,) = _data(c, run_id, _kpi(kpi, **filters))
    assert result["status"] == "ok", result
    data: dict[str, Any] = result["data"]
    return data


def test_the_months_own_kpis_equal_the_hand_counts_and_their_lists(
    portal: Portal, run_id: int
) -> None:
    with portal.client("analyst") as c:
        assert _value(c, run_id, "match_pct") == {
            "value": 62.13,
            "unmatched": 64,
            "previous": None,
            "better": "higher",
        }
        assert len(_list(c, run_id, "unmatched")) == 64
        silent = _value(c, run_id, "silent_unexplained")
        assert (silent["value"], silent["days"]) == (7, 90)
        assert len(_list(c, run_id, "silent_unexplained")) == 7
        assert _value(c, run_id, "probable_swaps")["value"] == 14
        assert len(_list(c, run_id, "probable_swaps")) == 14
        gap = _value(c, run_id, "customers_gap")
        assert (gap["value"], gap["total"]) == (28, 108)
        assert len(_rows(c, f"/api/v1/runs/{run_id}/customers", flag="with_gap")) == 28
        assert _value(c, run_id, "overdue_lines")["value"] == 0


def test_the_silent_kpi_follows_its_setting(portal: Portal, run_id: int) -> None:
    portal_days = 36500  # nothing is silent that long
    with portal.client("administrator") as c:
        url = "/api/v1/settings/silent_unit_days"
        etag = c.get(url).headers["etag"]
        answer = c.patch(url, json={"value": portal_days}, headers={"If-Match": etag})
        assert answer.status_code == 200, answer.text
        silent = _value(c, run_id, "silent_unexplained")
        assert (silent["value"], silent["days"]) == (0, portal_days)
        assert _list(c, run_id, "silent_unexplained") == []


def test_overdue_counts_only_overdue_lines(portal: Portal, run_id: int) -> None:
    # The fixtures have no such line: two overdue and one of another kind, by hand.
    for kind in ("overdue", "overdue", "no_last_invoice_date"):
        portal.query(
            "INSERT INTO recon.billing_overdue_line (run_id, ax_entity, kind) "
            "VALUES (:r, '41', :k) RETURNING id",
            r=run_id,
            k=kind,
        )
    with portal.client("analyst") as c:
        assert _value(c, run_id, "overdue_lines")["value"] == 2
        assert len(_rows(c, f"/api/v1/runs/{run_id}/overdue", kind="overdue")) == 2


def test_without_an_earlier_published_month_there_is_no_value(portal: Portal, run_id: int) -> None:
    _clone_run(portal, run_id, date(2026, 10, 1), "succeeded")  # earlier, but not published
    with portal.client("analyst") as c:
        new = _value(c, run_id, "new_unexplained")
        assert (new["value"], new["resolved"], new["previous"]) == (None, None, None)
        assert _value(c, run_id, "stuck_unexplained")["value"] is None
        for name in ("new_unexplained", "resolved_unexplained", "stuck_unexplained"):
            assert _list(c, run_id, name) == []


def test_month_to_month_kpis_equal_the_hand_counts_and_their_lists(
    portal: Portal, run_id: int
) -> None:
    _september(portal, run_id)
    with portal.client("analyst") as c:
        new = _value(c, run_id, "new_unexplained")
        # September has no month before it, so its own "new" is unknown.
        assert (new["value"], new["resolved"], new["previous"]) == (19, 7, None)
        assert _value(c, run_id, "stuck_unexplained")["value"] == 15
        assert {d["unit_status"] for d in _list(c, run_id, "new_unexplained")} == {"Active"}
        assert len(_list(c, run_id, "new_unexplained")) == 19
        assert len(_list(c, run_id, "stuck_unexplained")) == 15
        resolved = _list(c, run_id, "resolved_unexplained")
        assert len(resolved) == 7
        assert "GONE-1" in {d["device_key"] for d in resolved}
        # 14 swaps in November; September is a copy without rows that are swaps or not: a number.
        assert isinstance(_value(c, run_id, "probable_swaps")["previous"], int)


def test_a_filtered_card_still_equals_its_filtered_list(portal: Portal, run_id: int) -> None:
    _september(portal, run_id)
    with portal.client("analyst") as c:
        for name in ("new_unexplained", "stuck_unexplained", "silent_unexplained"):
            for key, value in (("company", "PKEA_BBP"), ("service", "Google")):
                data = _value(c, run_id, name, **{key: value})
                assert data["value"] == len(_list(c, run_id, name, **{key: value})), (name, key)


@pytest.mark.parametrize("kpi", ["overdue_lines", "customers_gap", "open_cases"])
def test_kpis_that_do_not_count_devices_refuse_device_filters(
    portal: Portal, run_id: int, kpi: str
) -> None:
    with portal.client("analyst") as c:
        (result,) = _data(c, run_id, _kpi(kpi, region="greece"))
    assert result["status"] == "invalid"


def test_case_counts_are_for_everyone_but_the_case_list_is_not(portal: Portal, run_id: int) -> None:
    _published(portal, run_id)
    # The clock is 20 December 2026: due that day is not overdue yet.
    portal.query("DELETE FROM core.review_case RETURNING id")
    for key, state, due in (
        ("A", "open", date(2026, 12, 19)),
        ("B", "investigating", date(2026, 12, 20)),
        ("C", "open", None),
        ("D", "resolved", date(2026, 12, 1)),
    ):
        code = "other" if state == "resolved" else None
        portal.query(
            "INSERT INTO core.review_case (subject_type, subject_key, opened_in_period, state, "
            "due_date, resolution_code) VALUES ('device', :k, '2026-11-01', :s, :d, :c) "
            "RETURNING id",
            k=key,
            s=state,
            d=due,
            c=code,
        )
    with portal.client("analyst") as c:
        assert [r["subject_key"] for r in _rows(c, "/api/v1/cases", list="overdue")] == ["A"]
        assert len(_rows(c, "/api/v1/cases", list="live")) == 3
    for role in ("viewer", "operations"):
        with portal.client(role) as c:
            data = _value(c, run_id, "open_cases")
            assert data == {"value": 3, "overdue": 1, "previous": None, "better": "lower"}
            assert c.get("/api/v1/cases", params={"list": "live"}).status_code == 403


def _download(portal: Portal, c: TestClient, run_id: int, **body: Any) -> list[tuple[Any, ...]]:
    started = c.post(f"/api/v1/runs/{run_id}/list-exports", json=body)
    assert started.status_code == 202, started.text
    export_id = started.json()["export_id"]
    portal.run_jobs()
    done = c.get(f"/api/v1/exports/{export_id}").json()
    assert done["status"] == "succeeded", done
    assert done["file_name"] == f"{body['list']}_2026-11.xlsx"
    file = c.get(f"/api/v1/exports/{export_id}/download")
    assert file.status_code == 200
    book = load_workbook(io.BytesIO(file.content))
    rows = list(book.worksheets[0].iter_rows(values_only=True))
    assert done["rows"] == len(rows) - 1
    return rows


def test_operations_downloads_exactly_the_rows_on_screen(portal: Portal, run_id: int) -> None:
    _published(portal, run_id)
    _september(portal, run_id)
    with portal.client("operations") as c:
        for name in ("unmatched", "new_unexplained", "resolved_unexplained", "probable_swaps"):
            rows = _download(portal, c, run_id, list=name)
            assert rows[0][0] == "Device key"
            shown = [d["device_key"] for d in _list(c, run_id, name)]
            assert [str(r[0]) for r in rows[1:]] == shown, name
        gap = _download(portal, c, run_id, list="customers_gap")
        assert len(gap) - 1 == 28
        assert gap[0][:3] == ("Customer key", "Customer from AX", "Customer name")
        assert all(r[2] for r in gap[1:])
        assert len(_download(portal, c, run_id, list="overdue_lines")) - 1 == 0
        assert len(_download(portal, c, run_id, list="active_not_billed")) - 1 == 0
        # Typed on the screen: part of the name, ignoring case.
        typed = _download(
            portal, c, run_id, list="unmatched", filters={"company": "~pkea", "region": "greece"}
        )
        want = [
            d["device_key"]
            for d in _list(c, run_id, "unmatched", region="greece")
            if "pkea" in (d["td_company"] or "").lower()
        ]
        assert want
        assert [str(r[0]) for r in typed[1:]] == want
    made = [a for a in portal.audit() if a["action"] == "export.create"]
    assert len(made) == 8
    assert {a["actor_id"] for a in made} == {portal.user_ids["operations"]}


def test_a_viewer_can_neither_start_nor_fetch_a_list_download(portal: Portal, run_id: int) -> None:
    _published(portal, run_id)
    with portal.client("operations") as c:
        body = {"list": "probable_swaps"}
        export_id = c.post(f"/api/v1/runs/{run_id}/list-exports", json=body).json()["export_id"]
        portal.run_jobs()
        assert c.get(f"/api/v1/exports/{export_id}/download").status_code == 200
        # The whole workbook stays with those who run reconciliations.
        assert c.post(f"/api/v1/runs/{run_id}/exports", json={"format": "xlsx"}).status_code == 403
    for role in ("viewer", "auditor"):
        with portal.client(role) as c:
            assert c.post(f"/api/v1/runs/{run_id}/list-exports", json=body).status_code == 403
            assert c.get(f"/api/v1/exports/{export_id}").status_code == 404
            assert c.get(f"/api/v1/exports/{export_id}/download").status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"list": "everything"},
        {"list": "customers_gap", "filters": {"region": "greece"}},
        {"list": "unmatched", "filters": {"business_line": "~4"}},
    ],
)
def test_a_list_or_filter_that_does_not_exist_is_422(
    portal: Portal, run_id: int, body: dict[str, Any]
) -> None:
    with portal.client("analyst") as c:
        assert c.post(f"/api/v1/runs/{run_id}/list-exports", json=body).status_code == 422


def test_operations_sees_published_runs_only(portal: Portal, run_id: int) -> None:
    with portal.client("operations") as c:
        body = {"list": "unmatched"}
        assert c.post(f"/api/v1/runs/{run_id}/list-exports", json=body).status_code == 404
        assert c.get(f"/api/v1/runs/{run_id}/devices").status_code == 404


TEAMS = {
    "sales": ["overdue_lines", "customers_gap", "new_unexplained"],
    "support": ["silent_unexplained", "stuck_unexplained", "open_cases"],
    "implementation": ["probable_swaps", "new_unexplained", "active_not_billed"],
    "management": ["match_pct", "new_unexplained", "customers_gap", "open_cases"],
    "connections": ["connections_by_product", "connections_b2b", "connections_b2c"],
}


@pytest.mark.parametrize("role", ROLES)
def test_every_role_opens_the_ready_made_dashboards_and_nobody_changes_them(
    portal: Portal, role: str
) -> None:
    with portal.client(role) as c:
        listed = [d for d in c.get("/api/v1/dashboards").json() if d["kind"] == "team"]
        assert {d["team"] for d in listed} == set(TEAMS)
        for d in listed:
            url = f"/api/v1/dashboards/{d['id']}"
            opened = c.get(url)
            layout = opened.json()["layout"]
            assert [w["config"].get("kpi", w["type"]) for w in layout["widgets"]] == TEAMS[
                d["team"]
            ]
            assert d["editable"] is False
            etag = {"If-Match": opened.headers["etag"]}
            assert c.patch(url, json={"name": "Mine"}, headers=etag).status_code == 403
            assert c.delete(url).status_code in (403, 409)
            assert c.post(f"{url}/shares", json={"role": "viewer"}).status_code in (403, 409)
            assert c.get(url).json()["name"] == d["name"]


def test_a_copy_of_a_team_dashboard_is_ones_own(portal: Portal) -> None:
    with portal.client("operations") as c:
        sales = next(d for d in c.get("/api/v1/dashboards").json() if d["team"] == "sales")
        copy = c.post(f"/api/v1/dashboards/{sales['id']}/copy", json={"name": None})
        assert copy.status_code == 201, copy.text
        assert (copy.json()["kind"], copy.json()["editable"], copy.json()["team"]) == (
            "own",
            True,
            None,
        )
