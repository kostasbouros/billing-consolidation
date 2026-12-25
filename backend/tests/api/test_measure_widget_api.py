"""The general widget 'measure' (ADR 0012) through widget-data and the dashboards API.

Hand values: tests/fixtures/EXPECTED.md.
"""

from typing import Any

import pytest

from app.api.deps import get_builder_enabled
from tests.api.portal import Portal
from tests.api.test_publish_lock_api import _ran
from tests.api.test_widget_data_api import _data

URL = "/api/v1/dashboards"


def _measure(measure: str, **config: Any) -> dict[str, Any]:
    return {
        "id": "m1",
        "type": "measure",
        "version": 1,
        "config": {"measure": measure, **config},
    }


def _placed(widget: dict[str, Any]) -> dict[str, Any]:
    return {**widget, "x": 0, "y": 0, "w": 6, "h": 7}


@pytest.fixture
def builder(portal: Portal) -> Portal:
    portal.app.dependency_overrides[get_builder_enabled] = lambda: True
    return portal


def test_a_combination_answers_its_number_parts_and_link(builder: Portal) -> None:
    run_id = _ran(builder)
    w = _measure("unexplained", break_down_by="unit_status", filters={"region": "greece"})
    with builder.client("analyst") as c:
        (result,) = _data(c, run_id, w)
        query = "outcome=unexplained&region=greece"
        rows = c.get(f"/api/v1/runs/{run_id}/devices?{query}").json()["items"]
    assert result["status"] == "ok"
    data = result["data"]
    assert data["value"] == len(rows) == sum(r["count"] for r in data["rows"])
    assert data["chart"] == "bar"  # not chosen: a split is drawn as bars
    assert data["opens"] == {
        "list": None,
        "filters": {"region": "greece", "outcome": "unexplained"},
        "blank": [],
        "count": len(rows),
    }
    assert (data["previous"], data["previous_reason"]) == (None, "no_earlier_month")


def test_a_refused_combination_says_why_and_the_others_answer(builder: Portal) -> None:
    run_id = _ran(builder)
    bad = _measure("open_cases", break_down_by="product")
    good = {**_measure("td_devices"), "id": "m2"}
    gone = {**_measure("revenue"), "id": "m3"}
    with builder.client("analyst") as c:
        refused, ok, retired = _data(c, run_id, bad, good, gone)
    assert refused == {
        "id": "m1",
        "status": "invalid",
        "data": None,
        "reason": "breakdown_not_allowed",
    }
    assert (ok["status"], ok["data"]["value"], ok["data"]["chart"]) == ("ok", 157, "number")
    assert retired["status"] == "retired"


def test_a_dashboard_keeps_a_retired_widget_but_takes_no_new_one(builder: Portal) -> None:
    gone = _placed(_measure("revenue"))
    with builder.client("analyst") as c:
        assert c.post(URL, json={"name": "x", "layout": {"widgets": [gone]}}).status_code == 422
        bad = _placed(_measure("open_cases", break_down_by="product"))
        assert c.post(URL, json={"name": "x", "layout": {"widgets": [bad]}}).status_code == 422
        good = _placed(_measure("unexplained", break_down_by="product"))
        made = c.post(URL, json={"name": "x", "layout": {"widgets": [good]}})
        assert made.status_code == 201, made.text
        url = f"{URL}/{made.json()['id']}"
        # A measure retired after it was saved.
        builder.query(
            "UPDATE core.dashboard "
            "SET layout = CAST(replace(CAST(layout AS text), 'unexplained', 'revenue') AS jsonb) "
            "WHERE id = :i RETURNING id",
            i=made.json()["id"],
        )
        etag = c.get(url).headers["etag"]
        moved = {**gone, "x": 3}
        saved = c.patch(url, json={"layout": {"widgets": [moved]}}, headers={"If-Match": etag})
        assert saved.status_code == 422  # not the stored settings: it had a split
        moved["config"] = {"measure": "revenue", "break_down_by": "product"}
        saved = c.patch(url, json={"layout": {"widgets": [moved]}}, headers={"If-Match": etag})
        assert saved.status_code == 200, saved.text
        etag = saved.headers["etag"]
        second = {**moved, "id": "m2"}
        two = {"layout": {"widgets": [moved, second]}}
        assert c.patch(url, json=two, headers={"If-Match": etag}).status_code == 422


def test_while_the_builder_is_off_the_new_type_is_not_offered(portal: Portal) -> None:
    portal.app.dependency_overrides[get_builder_enabled] = lambda: False
    run_id = _ran(portal)
    with portal.client("analyst") as c:
        assert c.get("/api/v1/dashboard-measures").json()["enabled"] is False
        (result,) = _data(c, run_id, _measure("td_devices"))
        assert result["status"] == "retired"
        layout = {"widgets": [_placed(_measure("td_devices"))]}
        assert c.post(URL, json={"name": "x", "layout": layout}).status_code == 422
