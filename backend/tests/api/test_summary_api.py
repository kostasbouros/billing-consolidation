"""Monthly AI summary (Phase 10 spec, ADR 0007). The provider is always a fake here: tests never
reach a real model, cost nothing and need no network."""

import asyncio
import json
from datetime import date
from typing import Any

from app.api.deps import get_summary_enabled
from app.db import jobs
from app.db.summary import SUMMARY_JOB, facts, summary_handler
from tests.api.portal import NOW, Portal
from tests.api.test_publish_lock_api import _publish, _ran
from tests.api.test_retention import _published_month

URL = "/api/v1/periods/2026-11/summary"


class FakeProvider:
    model = "fake-model"

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    async def summarize(self, facts_json: str, lang: str) -> str:
        self.sent.append((facts_json, lang))
        return "Τον Νοέμβριο ..."

    async def translate(self, request_json: str, language: str) -> list[dict[str, str]]:
        raise AssertionError("not a translation")

    async def propose_widgets(
        self, request_json: str, choices: str, schema: dict[str, Any]
    ) -> dict[str, Any]:
        raise AssertionError("not a proposal")


def _on(portal: Portal) -> None:
    portal.app.dependency_overrides[get_summary_enabled] = lambda: True


def _write(portal: Portal, provider: FakeProvider) -> None:
    handlers = {SUMMARY_JOB: summary_handler(provider)}
    asyncio.run(jobs.process_one(portal.sm, handlers, "test", now=NOW, rand=lambda: 0.0))


def test_off_by_default_says_so_and_refuses_to_start(portal: Portal) -> None:
    _published_month(portal)
    with portal.client("analyst") as c:
        assert c.get(URL).json() == {
            "enabled": False,
            "writing": False,
            "error": None,
            "summary": None,
        }
        response = c.post(URL, json={"lang": "el"})
    assert response.status_code == 409
    assert "off" in response.json()["title"]


def test_a_summary_is_written_from_counts_only_and_shown_to_everyone(portal: Portal) -> None:
    _published_month(portal)
    _on(portal)
    provider = FakeProvider()
    with portal.client("analyst") as c:
        assert c.post(URL, json={"lang": "el"}).status_code == 202
        assert c.get(URL).json()["writing"] is True
    _write(portal, provider)

    facts_json, lang = provider.sent[0]
    sent = json.loads(facts_json)
    assert lang == "el"
    assert sent["period"] == "2026-11"
    assert sent["kpis"]["td_units"] == 157  # tests/fixtures/EXPECTED.md, Phase 4
    assert sent["previous"] is None
    # Nothing that identifies a device, a vehicle or a customer leaves the portal.
    keys = portal.query("SELECT device_key FROM recon.device_result LIMIT 50")
    customers = portal.query("SELECT customer_key FROM recon.customer_result LIMIT 50")
    for (value,) in keys + customers:
        assert value not in facts_json
    with portal.client("viewer") as c:
        body = c.get(URL).json()
    assert body["enabled"] is True and body["writing"] is False
    assert body["summary"]["text"] == "Τον Νοέμβριο ..."
    assert body["summary"]["model"] == "fake-model"
    assert body["summary"]["facts"] == sent
    started = [a for a in portal.audit() if a["action"] == "summary.create"]
    assert [a["actor_id"] for a in started] == [portal.user_ids["analyst"]]


def test_matched_is_by_id_or_vehicle_as_on_the_dashboard(portal: Portal) -> None:
    _published_month(portal)
    # An old history month without a vehicle figure: matched is unknown, not a lower number.
    portal.query(
        "INSERT INTO recon.period_kpi (period, matched) VALUES ('2026-10-01', 90) RETURNING id"
    )

    async def read() -> dict[str, Any]:
        async with portal.sm() as db:
            return await facts(db, date(2026, 11, 1))

    sent = asyncio.run(read())
    # tests/fixtures/EXPECTED.md: 97 by ID and 8 by vehicle on the 3DT side.
    assert (sent["kpis"]["matched"], sent["kpis"]["matched_by_id"]) == (105, 97)
    assert "name_matched" not in sent["kpis"]
    assert sent["previous"]["kpis"] == {"matched_by_id": 90}


def test_a_month_without_a_published_run_is_refused(portal: Portal) -> None:
    _ran(portal)  # a run, not published
    _on(portal)
    with portal.client("analyst") as c:
        response = c.post(URL, json={"lang": "en"})
    assert response.status_code == 409
    assert "published" in response.json()["title"]


def test_a_second_request_while_one_is_being_written_is_refused(portal: Portal) -> None:
    _published_month(portal)
    _on(portal)
    with portal.client("analyst") as c:
        assert c.post(URL, json={"lang": "el"}).status_code == 202
        assert c.post(URL, json={"lang": "el"}).status_code == 409


def test_an_unknown_language_is_refused(portal: Portal) -> None:
    _on(portal)
    with portal.client("analyst") as c:
        assert c.post(URL, json={"lang": "fr"}).status_code == 422


class FailingProvider(FakeProvider):
    async def summarize(self, facts_json: str, lang: str) -> str:
        raise jobs.PermanentJobError("no Anthropic API key is set (ANTHROPIC_API_KEY)")


def test_a_failed_summary_says_why_until_one_succeeds(portal: Portal) -> None:
    _published_month(portal)
    _on(portal)
    with portal.client("analyst") as c:
        assert c.post(URL, json={"lang": "el"}).status_code == 202
        _write(portal, FailingProvider())
        body = c.get(URL).json()
        assert body["writing"] is False and body["summary"] is None
        assert "ANTHROPIC_API_KEY" in body["error"]
        assert c.post(URL, json={"lang": "el"}).status_code == 202
        _write(portal, FakeProvider())
        body = c.get(URL).json()
    assert body["error"] is None
    assert body["summary"]["text"] == "Τον Νοέμβριο ..."


def test_a_summary_of_an_earlier_run_is_marked_out_of_date(portal: Portal) -> None:
    _published_month(portal)
    _on(portal)
    with portal.client("analyst") as c:
        assert c.post(URL, json={"lang": "el"}).status_code == 202
        _write(portal, FakeProvider())
        assert c.get(URL).json()["summary"]["stale"] is False
    rerun = _ran(portal, upload=False)
    with portal.client("billing_manager") as c:
        assert _publish(c, rerun).status_code == 200
    with portal.client("analyst") as c:
        assert c.get(URL).json()["summary"]["stale"] is True
        assert c.post(URL, json={"lang": "el"}).status_code == 202
        _write(portal, FakeProvider())
        assert c.get(URL).json()["summary"]["stale"] is False
