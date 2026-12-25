"""Widgets proposed by the AI (ADR 0013). The AI is always a fake: no network, no cost."""

import asyncio
import json
import logging
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_builder_enabled, get_summary_enabled
from app.dashboards import proposals as rules
from app.db import jobs
from app.db.proposals import A_DAY, PROPOSAL_JOB, proposal_handler
from app.db.retention import purge
from tests.api.portal import NOW, Portal
from tests.api.test_publish_lock_api import _publish, _ran
from tests.api.test_widget_data_api import _data

URL = "/api/v1/dashboard-proposals"


def _w(**given: Any) -> dict[str, Any]:
    base = {
        "type": "measure",
        "measure": "",
        "break_down_by": "",
        "months": 0,
        "years": 0,
        "change": "",
        "sort": "",
        "chart": "",
        "rows": 0,
        "filters": [],
        "why": "It answers the request.",
    }
    return base | given


def _named(dimension: str, value: str) -> dict[str, Any]:
    return {"dimension": dimension, "value": value, "blank": False}


class FakeAi:
    model = "fake-model"

    def __init__(self, *widgets: dict[str, Any], fail: Exception | None = None) -> None:
        self.answer = {"widgets": list(widgets), "not_possible": []}
        self.fail = fail
        self.sent: list[tuple[str, str]] = []

    async def summarize(self, facts_json: str, lang: str) -> str:
        raise AssertionError("not a summary")

    async def translate(self, request_json: str, language: str) -> list[dict[str, str]]:
        raise AssertionError("not a translation")

    async def propose_widgets(
        self, request_json: str, choices: str, schema: dict[str, Any]
    ) -> dict[str, Any]:
        self.sent.append((request_json, choices))
        if self.fail:
            raise self.fail
        return self.answer


@pytest.fixture
def run_id(portal: Portal) -> int:
    portal.app.dependency_overrides[get_builder_enabled] = lambda: True
    portal.app.dependency_overrides[get_summary_enabled] = lambda: True
    return _ran(portal)


def _ask(c: TestClient, run_id: int, text: str = "Unexplained devices by product") -> Any:
    return c.post(URL, json={"run_id": run_id, "text": text, "lang": "en"})


def _work(portal: Portal, ai: FakeAi) -> None:
    handlers = {PROPOSAL_JOB: proposal_handler(ai)}
    asyncio.run(jobs.process_one(portal.sm, handlers, "test", now=NOW, rand=lambda: 0.0))


def _answer(portal: Portal, c: TestClient, run_id: int, ai: FakeAi, text: str = "abc") -> Any:
    started = _ask(c, run_id, text)
    assert started.status_code == 202, started.text
    url = f"{URL}/{started.json()['id']}"
    assert c.get(url).json()["status"] == "waiting"
    _work(portal, ai)
    return c.get(url).json()


def test_the_owners_request_for_growth_gives_a_widget_with_figures(
    portal: Portal, run_id: int
) -> None:
    """Their own words of 25 December 2026, answered "Not possible" before ADR 0014."""
    text = (
        "a widget to show the per year, month and product growth or loss in percentage and values"
    )
    growth = {"months": 12, "years": 2, "change": "previous"}
    ai = FakeAi(_w(measure="connections", break_down_by="product", **growth))
    with portal.client("analyst") as c:
        got = _answer(portal, c, run_id, ai, text)
        assert (got["status"], got["refused"]) == ("ready", [])
        (w,) = got["widgets"]
        widget = {"id": "a", "type": w["type"], "version": w["version"], "config": w["config"]}
        (result,) = _data(c, run_id, widget)
    assert result["status"] == "ok"
    assert [(m["period"], m["year"], m["value"]) for m in result["data"]["months"]] == [
        ("2026-11", None, 146),
        ("2026-11", 2026, 146),
    ]


def test_a_proposal_is_settings_that_the_dashboard_takes_as_they_are(
    portal: Portal, run_id: int
) -> None:
    region = [_named("region", "greece")]
    ai = FakeAi(
        _w(measure="unexplained", break_down_by="product", months=6, filters=region),
        _w(measure="open_cases", break_down_by="product"),
    )
    with portal.client("analyst") as c:
        got = _answer(portal, c, run_id, ai)
        assert got["status"] == "ready"
        (w,) = got["widgets"]
        assert w["config"] == {
            "measure": "unexplained",
            "break_down_by": "product",
            "months": 6,
            "filters": {"region": "greece"},
        }
        assert (w["type"], w["version"], w["names"]) == ("measure", 1, [])
        assert got["refused"] == [
            {"type": "measure", "measure": "open_cases", "reason": "breakdown_not_allowed"}
        ]
        widget = {"id": "a"} | {k: w[k] for k in ("type", "version", "config")}
        (result,) = _data(c, run_id, widget)
        assert result["status"] == "ok"


def test_the_provider_is_sent_the_request_and_the_choices_only(portal: Portal, run_id: int) -> None:
    ai = FakeAi()
    with portal.client("analyst") as c:
        _answer(portal, c, run_id, ai, "Devices of ACME")
    ((request, choices),) = ai.sent
    assert json.loads(request) == {"request": "Devices of ACME", "language": "English"}
    assert choices == rules.choices()  # fixed: made without the database


def test_names_are_looked_up_in_the_run_and_never_dropped(portal: Portal, run_id: int) -> None:
    with portal.client("analyst") as c:
        rows = c.post(
            f"/api/v1/runs/{run_id}/filter-values", json={"dimension": "product", "search": ""}
        ).json()["values"]
        products = {r["key"] for r in rows}
        assert {"WITH U CAR", "WITH U MOTO", "SFM"} <= products
        ai = FakeAi(
            _w(measure="devices", filters=[_named("product", "sfm")]),
            _w(measure="devices", filters=[_named("product", "with u")]),
            _w(measure="devices", filters=[_named("product", "nothing like it")]),
        )
        one, several, none = _answer(portal, c, run_id, ai)["widgets"]
    assert one["config"]["filters"] == {"product": "SFM"}
    assert one["names"][0]["key"] == "SFM"
    # Not settled: the widget says so, and its settings have no filter that would hide it.
    assert "filters" not in several["config"]
    assert several["names"][0]["key"] is None
    assert {o["key"] for o in several["names"][0]["options"]} == {"WITH U CAR", "WITH U MOTO"}
    assert (none["names"][0]["key"], none["names"][0]["options"]) == (None, [])
    assert none["names"][0]["text"] == "nothing like it"


def test_an_exact_name_wins_over_longer_ones(portal: Portal, run_id: int) -> None:
    portal.query(
        "UPDATE recon.device_result SET product_info = 'SFM PLUS' WHERE id = "
        "(SELECT min(id) FROM recon.device_result WHERE product_info = 'SFM') RETURNING id"
    )
    ai = FakeAi(_w(measure="devices", filters=[_named("product", "SFM")]))
    with portal.client("analyst") as c:
        (w,) = _answer(portal, c, run_id, ai)["widgets"]
    assert w["config"]["filters"] == {"product": "SFM"}
    assert len(w["names"][0]["options"]) == 2


def test_one_request_at_a_time_and_a_daily_limit(portal: Portal, run_id: int) -> None:
    with portal.client("analyst") as c, portal.client("billing_manager") as other:
        assert _ask(c, run_id).status_code == 202
        assert _ask(c, run_id).status_code == 409
        assert _ask(other, run_id).status_code == 202  # each person has their own
        portal.query(
            "UPDATE core.job SET status = 'succeeded' WHERE kind = :k RETURNING id",
            k=PROPOSAL_JOB,
        )
        portal.query(
            "INSERT INTO core.job (kind, payload, status, created_by) "
            "SELECT kind, payload, status, created_by FROM core.job, generate_series(2, :n) "
            "WHERE kind = :k AND created_by = :u RETURNING id",
            n=A_DAY,
            k=PROPOSAL_JOB,
            u=portal.user_ids["analyst"],
        )
        assert _ask(c, run_id).status_code == 429
        assert _ask(other, run_id).status_code == 202
        portal.query(
            "UPDATE core.job SET created_at = created_at - INTERVAL '25 hours' "
            "WHERE kind = :k RETURNING id",
            k=PROPOSAL_JOB,
        )
        assert _ask(c, run_id).status_code == 202


def test_a_request_is_its_authors_own(portal: Portal, run_id: int) -> None:
    with portal.client("analyst") as c, portal.client("administrator") as admin:
        id_ = _ask(c, run_id, "Devices of ACME").json()["id"]
        assert admin.get(f"{URL}/{id_}").status_code == 404
        assert admin.get(f"/api/v1/jobs/{id_}").status_code == 404
        assert c.get(f"{URL}/{id_}").status_code == 200


def test_who_may_ask_and_about_which_run(portal: Portal, run_id: int) -> None:
    with portal.client("viewer") as viewer, portal.client("auditor") as auditor:
        assert _ask(viewer, run_id).status_code == 404  # not published
        with portal.client("billing_manager") as c:
            assert _publish(c, run_id).status_code == 200
        assert _ask(viewer, run_id).status_code == 202
        assert _ask(auditor, run_id).status_code == 403


@pytest.mark.parametrize("off", [get_builder_enabled, get_summary_enabled])
def test_off_with_the_builder_or_the_ai(portal: Portal, run_id: int, off: Any) -> None:
    portal.app.dependency_overrides[off] = lambda: False
    with portal.client("analyst") as c:
        assert _ask(c, run_id).status_code == 409
        assert c.get("/api/v1/dashboard-measures").json()["ai"] is False


def test_a_bad_request_is_refused(portal: Portal, run_id: int) -> None:
    with portal.client("analyst") as c:
        assert _ask(c, run_id, "  ").status_code == 422
        assert _ask(c, run_id, "x" * 1001).status_code == 422
        body = {"run_id": run_id, "text": "devices", "lang": "xx"}
        assert c.post(URL, json=body).status_code == 422
        assert c.get("/api/v1/dashboard-measures").json()["ai"] is True


def test_a_failure_says_why_and_lets_the_person_ask_again(portal: Portal, run_id: int) -> None:
    no_key = jobs.PermanentJobError("no Anthropic API key is set (ANTHROPIC_API_KEY)")
    with portal.client("analyst") as c:
        got = _answer(portal, c, run_id, FakeAi(fail=no_key))
        assert got["status"] == "failed"
        assert got["error"] == "no Anthropic API key is set (ANTHROPIC_API_KEY)"
        assert _ask(c, run_id).status_code == 202


def test_the_request_is_in_no_log_or_audit_row_and_goes_after_two_days(
    portal: Portal, run_id: int, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    with portal.client("analyst") as c:
        _answer(portal, c, run_id, FakeAi(fail=ValueError("ACME LTD")), "Devices of ACME LTD")
        _work(portal, FakeAi(_w(measure="devices", filters=[_named("customer", "ACME LTD")])))
    assert "ACME" not in caplog.text
    (row,) = [a for a in portal.audit() if a["action"] == "widget_proposal.create"]
    assert row["after"] == {"kind": PROPOSAL_JOB, "payload": {"characters": 19}}
    assert "ACME" not in json.dumps(portal.audit(), default=str)

    def left() -> int:
        found = portal.query("SELECT id FROM core.job WHERE kind = :k", k=PROPOSAL_JOB)
        return len(found)

    asyncio.run(purge(portal.sm, portal.upload_dir, now=NOW + timedelta(days=1)))
    assert left() == 1
    asyncio.run(purge(portal.sm, portal.upload_dir, now=NOW + timedelta(days=3)))
    assert left() == 0
