"""POST /runs/{id}/widget-data (phase-6 spec, plan 6.6) on the fixture run.

A widget's count must equal the device grid's with the same filters, and is computed with the
viewer's permissions. Hand values are typed from tests/fixtures/EXPECTED.md (Phases 2 and 4).
"""

from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.portal import Portal
from tests.api.test_publish_lock_api import _publish, _ran
from tests.api.test_results_api import _n


def _data(c: TestClient, run_id: int, *widgets: dict[str, Any]) -> list[dict[str, Any]]:
    response = c.post(f"/api/v1/runs/{run_id}/widget-data", json={"widgets": list(widgets)})
    assert response.status_code == 200, response.text
    results: list[dict[str, Any]] = response.json()["results"]
    assert [r["id"] for r in results] == [w["id"] for w in widgets]
    return results


def _kpi(kpi: str, **filters: str) -> dict[str, Any]:
    return {
        "id": f"{kpi}-{len(filters)}",
        "type": "kpi_card",
        "version": 1,
        "config": {"kpi": kpi, "filters": filters},
    }


FILTERS = [
    ("customer", "542655552"),
    ("company", "PKEA_BBP"),
    ("product", "SFM"),
    ("service", "Google"),
    ("region", "greece"),
    ("business_line", "41"),
    ("unit_status", "Active"),
    ("outcome", "unexplained"),
]


@pytest.fixture
def run_id(portal: Portal) -> int:
    return _ran(portal)


def test_a_kpi_widget_count_equals_the_grid_for_every_dimension(
    portal: Portal, run_id: int
) -> None:
    with portal.client("analyst") as c:
        for dimension, value in FILTERS:
            (result,) = _data(c, run_id, _kpi("devices", **{dimension: value}))
            assert result["status"] == "ok", (dimension, result)
            assert result["data"]["value"] == _n(
                c, run_id, f"list=in_figures&{dimension}={value}"
            ), dimension
        hand = {"customer": 42, "outcome": 22, "region": 157}  # less the inactive: 2 and 12
        for dimension, value in FILTERS:
            if dimension in hand:
                (result,) = _data(c, run_id, _kpi("devices", **{dimension: value}))
                assert result["data"]["value"] == hand[dimension], dimension


def test_unfiltered_kpis_equal_the_hand_counts(portal: Portal, run_id: int) -> None:
    with portal.client("analyst") as c:
        results = _data(
            c,
            run_id,
            _kpi("devices"),
            _kpi("td_devices"),
            _kpi("matched"),
            _kpi("unexplained"),
            _kpi("ax_only"),
        )
    values = [r["data"]["value"] for r in results]
    # EXPECTED.md, 3DT side: matched = 97 matched_id + 8 matched_vehicle; match_pct 105 / 157
    assert values == [176, 157, 105, 22, 12]
    assert results[2]["data"]["percent"] == 66.88
    assert {r["data"]["previous"] for r in results} == {None}  # no earlier published run


def test_a_filtered_kpi_combines_its_filters(portal: Portal, run_id: int) -> None:
    with portal.client("analyst") as c:
        (result,) = _data(c, run_id, _kpi("unexplained", unit_status="Active"))
    assert result["data"]["value"] == 19  # EXPECTED.md: 10 + 9


def test_a_retired_widget_does_not_break_the_others(portal: Portal, run_id: int) -> None:
    retired = {"id": "old", "type": "pie", "version": 1, "config": {}}
    with portal.client("analyst") as c:
        gone, kpi = _data(c, run_id, retired, _kpi("unexplained"))
    assert gone == {"id": "old", "status": "retired", "data": None}
    assert kpi["status"] == "ok"
    assert kpi["data"]["value"] == 22


def test_an_invalid_config_is_invalid_not_422(portal: Portal, run_id: int) -> None:
    bad = {"id": "bad", "type": "kpi_card", "version": 1, "config": {"kpi": "revenue"}}
    with portal.client("analyst") as c:
        (result,) = _data(c, run_id, bad)
    assert result == {"id": "bad", "status": "invalid", "data": None}


def test_outcome_bar_segments_sum_to_td_devices(portal: Portal, run_id: int) -> None:
    bar = {"id": "bar", "type": "outcome_bar", "version": 1, "config": {}}
    with portal.client("analyst") as c:
        (result,) = _data(c, run_id, bar)
    segments = result["data"]["segments"]
    assert sum(segments.values()) == 157
    assert segments["matched_id"] == 97
    assert segments["matched_vehicle"] == 8  # 3DT side (the AX side has 7)
    assert segments["unexplained"] == 22
    assert "inactive_not_billed" not in segments  # in no figure
    assert "ax_only" not in segments  # not on the invoice


def test_every_widget_type_answers_on_the_fixture_run(portal: Portal, run_id: int) -> None:
    widgets = [
        {"id": "t", "type": "trend_12m", "version": 1, "config": {}},
        {"id": "c", "type": "top_customers_by_gap", "version": 1, "config": {"n": 3}},
        {"id": "u", "type": "unexplained_matrix", "version": 1, "config": {}},
        {"id": "i", "type": "import_status", "version": 1, "config": {}},
        {"id": "d", "type": "device_list", "version": 1, "config": {"limit": 5}},
    ]
    with portal.client("analyst") as c:
        trend, top, matrix, imports, listing = _data(c, run_id, *widgets)
        grid = c.get(f"/api/v1/runs/{run_id}/unexplained").json()
    assert {r["status"] for r in (trend, top, matrix, imports, listing)} == {"ok"}
    assert len(top["data"]["customers"]) == 3
    gaps = [abs(r["gap"]) for r in top["data"]["customers"]]
    assert gaps == sorted(gaps, reverse=True)
    assert matrix["data"]["rows"] == grid
    assert sum(r["devices"] for r in matrix["data"]["rows"]) == 22
    assert {s["source_type"]: s["ready"] for s in imports["data"]["sources"]} == {
        "invoice_3dt": 1,
        "ax": 1,
        "unit_listing": 1,
    }
    assert imports["data"]["published_at"] is None
    assert len(listing["data"]["devices"]) == 5
    assert isinstance(trend["data"]["points"], list)


def test_top_customers_gap_follows_the_filters(portal: Portal, run_id: int) -> None:
    top = {
        "id": "c",
        "type": "top_customers_by_gap",
        "version": 1,
        "config": {"n": 50, "filters": {"customer": "542655552"}},
    }
    with portal.client("analyst") as c:
        (result,) = _data(c, run_id, top)
        (row,) = [
            r
            for r in c.get(f"/api/v1/runs/{run_id}/customers?limit=200").json()["items"]
            if r["customer_key"] == "542655552"
        ]
    (only,) = result["data"]["customers"]
    assert only["customer_key"] == "542655552"
    assert only["gap"] == row["gap"]


def test_a_viewer_gets_404_for_an_unpublished_run_even_through_a_shared_dashboard(
    portal: Portal, run_id: int
) -> None:
    layout = {"widgets": [{**_kpi("unexplained"), "x": 0, "y": 0, "w": 2, "h": 2}]}
    with portal.client("billing_manager") as c:
        made = c.post("/api/v1/dashboards", json={"name": "Month", "layout": layout}).json()
        share = c.post(
            f"/api/v1/dashboards/{made['id']}/shares", json={"user_id": portal.user_ids["viewer"]}
        )
        assert share.status_code == 201
    with portal.client("viewer") as c:
        widgets = c.get(f"/api/v1/dashboards/{made['id']}").json()["layout"]["widgets"]
        url = f"/api/v1/runs/{run_id}/widget-data"
        assert c.post(url, json={"widgets": widgets}).status_code == 404
    with portal.client("billing_manager") as c:
        assert _publish(c, run_id).status_code == 200
    with portal.client("viewer") as c:
        assert c.post(url, json={"widgets": widgets}).status_code == 200


def test_more_than_50_widgets_is_422(portal: Portal, run_id: int) -> None:
    many = [{**_kpi("devices"), "id": str(i)} for i in range(51)]
    with portal.client("analyst") as c:
        response = c.post(f"/api/v1/runs/{run_id}/widget-data", json={"widgets": many})
    assert response.status_code == 422


def _clone_run(portal: Portal, run_id: int, period: date, status: str, keep: str = "true") -> None:
    """A copy of run_id's devices as a run of another month; keep is an SQL filter on the rows."""
    portal.query(
        "INSERT INTO core.period (period) VALUES (:p) ON CONFLICT DO NOTHING RETURNING id",
        p=period,
    )
    ((new,),) = portal.query(
        "INSERT INTO recon.recon_run (period, status, engine_version, totals, integrity_ok) "
        "SELECT :p, :s, engine_version, totals, integrity_ok "
        "FROM recon.recon_run WHERE id = :r RETURNING id",
        p=period,
        s=status,
        r=run_id,
    )
    cols = ", ".join(
        name
        for (name,) in portal.query(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'recon' AND table_name = 'device_result' "
            "AND column_name NOT IN ('id', 'run_id', 'created_at', 'updated_at')"
        )
    )
    portal.query(
        f"INSERT INTO recon.device_result (run_id, {cols}) "  # noqa: S608 - column names from the catalog
        f"SELECT :n, {cols} FROM recon.device_result WHERE run_id = :r AND ({keep}) RETURNING id",
        n=new,
        r=run_id,
    )


def test_previous_is_the_latest_published_run_of_an_earlier_month(
    portal: Portal, run_id: int
) -> None:
    # September, published: the November devices less the 19 Active unexplained (EXPECTED.md),
    # so 3 unexplained, 138 counted on the invoice, 105 matched (105 / 138 = 76.09 %).
    no_active_unexplained = (
        "NOT (outcome = 'unexplained' AND unit_status IS NOT DISTINCT FROM 'Active')"
    )
    _clone_run(portal, run_id, date(2026, 9, 1), "published", no_active_unexplained)
    _clone_run(portal, run_id, date(2026, 10, 1), "succeeded")  # later, but not published
    _clone_run(portal, run_id, date(2026, 12, 1), "published")  # published, but after November
    with portal.client("analyst") as c:
        unexplained, matched, active = _data(
            c,
            run_id,
            _kpi("unexplained"),
            _kpi("matched"),
            _kpi("unexplained", unit_status="Active"),
        )
    assert unexplained["data"] == {"value": 22, "previous": 3}
    assert matched["data"] == {
        "value": 105,
        "previous": 105,
        "percent": 66.88,
        "previous_percent": 76.09,
    }
    assert active["data"] == {"value": 19, "previous": 0}


def test_a_run_without_results_is_409_not_zeros(portal: Portal, run_id: int) -> None:
    with portal.client("analyst") as c:
        queued = c.post("/api/v1/runs", json={"period": "2026-11"})  # its job is not run
        assert queued.status_code == 202, queued.text
        run_id = int(queued.json()["run_id"])
        response = c.post(f"/api/v1/runs/{run_id}/widget-data", json={"widgets": [_kpi("devices")]})
    assert response.status_code == 409, response.text


def test_outcome_bar_segments_equal_the_grid_by_outcome(portal: Portal, run_id: int) -> None:
    """A bar segment opens Devices filtered on its outcome only where the counts agree. A vehicle
    match lists both sides in the grid (8 on the 3DT side, 7 on the AX side: EXPECTED.md), so
    that segment opens list=invoiced as well (frontend/src/dashboards/drill.ts)."""
    bar = {"id": "bar", "type": "outcome_bar", "version": 1, "config": {}}
    with portal.client("analyst") as c:
        (result,) = _data(c, run_id, bar)
        differ = {
            outcome
            for outcome, n in result["data"]["segments"].items()
            if _n(c, run_id, f"outcome={outcome}") != n
        }
    assert differ == {"matched_vehicle"}
