"""Screen translations (ADR 0008). The AI is always a fake: no network, no cost."""

import asyncio
import json
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_summary_enabled
from app.db import jobs, ui_texts
from app.db.ui_texts import TRANSLATE_JOB, translate_handler
from tests.api.portal import NOW, Portal

TEXTS = "/api/v1/ui-texts"
RO = "/api/v1/ui-languages/ro"
SAVE = {"key": "common.save", "en": "Save", "el": "Αποθήκευση"}
WAIT = {"key": "auth.wait_few", "en": "Wait {{count}} minutes", "el": "Περιμένετε {{count}} λεπτά"}
LINE = {"key": "list.line", "en": "Line", "el": "Γραμμή"}


class FakeAi:
    """Answers "ro:<English>", or what `say` gives for a key."""

    model = "fake-model"

    def __init__(self, **say: dict[str, str]) -> None:
        self.say = {k.replace("__", "."): v for k, v in say.items()}
        self.requests: list[dict[str, Any]] = []
        self.before: Callable[[], object] = lambda: None
        self.fail: set[str] = set()

    async def summarize(self, facts_json: str, lang: str) -> str:
        raise AssertionError("not a summary")

    async def translate(self, request_json: str, language: str) -> list[dict[str, str]]:
        assert language == "Romanian"
        request = json.loads(request_json)
        self.requests.append(request)
        if self.fail & {t["key"] for t in request["texts"]}:
            raise TimeoutError
        await asyncio.to_thread(self.before)
        return [
            {"key": t["key"], "text": f"ro:{t['en']}", "question": ""} | self.say.get(t["key"], {})
            for t in request["texts"]
        ]

    async def propose_widgets(
        self, request_json: str, choices: str, schema: dict[str, Any]
    ) -> dict[str, Any]:
        raise AssertionError("not a proposal")


@pytest.fixture
def on(portal: Portal) -> Portal:
    portal.app.dependency_overrides[get_summary_enabled] = lambda: True
    return portal


def _work(portal: Portal, ai: FakeAi) -> None:
    handlers = {TRANSLATE_JOB: translate_handler(ai)}
    asyncio.run(jobs.process_one(portal.sm, handlers, "test", now=NOW, rand=lambda: 0.0))


def _saved(c: TestClient) -> dict[str, dict[str, Any]]:
    return {t["key"]: t for t in c.get(RO).json()["texts"]}


def _person(c: TestClient, source: dict[str, str], text: str | None, url: str = RO) -> int:
    body = {"key": source["key"], "english": source["en"], "text": text}
    return c.put(f"{url}/texts", json=body).status_code


def test_translate_then_show_it_to_everyone(on: Portal) -> None:
    with on.client("administrator") as c:
        assert c.post(f"{RO}/translate", json={"texts": [SAVE, WAIT]}).status_code == 202
        assert c.get(RO).json()["translating"] is True
        assert c.post(f"{RO}/translate", json={"texts": [SAVE]}).status_code == 409  # one at a time
        _work(on, FakeAi())
        state = c.get(RO).json()
        assert (state["translating"], state["error"], state["enabled"]) == (False, None, False)
        assert _saved(c)["auth.wait_few"]["text"] == "ro:Wait {{count}} minutes"
        with on.client(None) as anyone:
            assert "ro" not in anyone.get(TEXTS).json()["texts"]  # not on show yet
            assert c.patch(RO, json={"enabled": True}).status_code == 204
            assert anyone.get(TEXTS).json()["texts"]["ro"] == {
                "common.save": "ro:Save",
                "auth.wait_few": "ro:Wait {{count}} minutes",
            }
        assert c.post(f"{RO}/translate", json={"texts": [SAVE]}).status_code == 409  # nothing left
    actions = [(a["action"], a["after"]) for a in on.audit() if a["action"].startswith("ui_")]
    assert actions[0] == ("ui_text.translate", {"lang": "ro", "translate": 2})
    assert actions[1][0] == "ui_language.update" and actions[1][1]["enabled"] is True


def test_a_question_or_a_lost_placeholder_waits_for_a_person(on: Portal) -> None:
    asked = "Is this an invoice line or a phone line?"
    ai = FakeAi(list__line={"text": "", "question": asked}, auth__wait_few={"text": "Așteptați"})
    with on.client("administrator") as c:
        c.post(f"{RO}/translate", json={"texts": [SAVE, WAIT, LINE]})
        _work(on, ai)
        saved = _saved(c)
        assert (saved["list.line"]["text"], saved["list.line"]["question"]) == (None, asked)
        assert (saved["auth.wait_few"]["text"], saved["auth.wait_few"]["question"]) == (None, None)
        assert _person(c, LINE, "  Linie de factură ") == 204
        line = _saved(c)["list.line"]
    assert (line["text"], line["question"], line["source"]) == ("Linie de factură", None, "person")


def test_the_ai_never_replaces_what_a_person_wrote(on: Portal) -> None:
    changed = SAVE | {"en": "Save changes"}
    with on.client("administrator") as c:
        assert _person(c, SAVE, "Salvează") == 204
        # Not even when the English changes, or when the person writes while the AI is at work.
        assert c.post(f"{RO}/translate", json={"texts": [changed]}).status_code == 409
        c.post(f"{RO}/translate", json={"texts": [LINE]})
        ai = FakeAi()
        ai.before = lambda: on.query(
            "INSERT INTO core.ui_text (lang, key, text, source, english) "
            "VALUES ('ro', 'list.line', 'Linie', 'person', 'Line') RETURNING id"
        )
        _work(on, ai)
        saved = _saved(c)
    assert (saved["common.save"]["text"], saved["list.line"]["text"]) == ("Salvează", "Linie")


def test_a_changed_english_text_is_translated_again(on: Portal) -> None:
    changed = SAVE | {"en": "Save changes"}
    with on.client("administrator") as c:
        c.post(f"{RO}/translate", json={"texts": [SAVE, LINE]})
        _work(on, FakeAi())
        assert c.post(f"{RO}/translate", json={"texts": [changed, LINE]}).status_code == 202
        ai = FakeAi()
        _work(on, ai)
        assert [t["key"] for t in ai.requests[0]["texts"]] == ["common.save"]
        assert ai.requests[0]["known"] == {"Save": "ro:Save", "Line": "ro:Line"}
        assert _saved(c)["common.save"]["text"] == "ro:Save changes"


def test_a_failed_batch_keeps_the_others_and_only_it_is_sent_again(
    on: Portal, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ui_texts, "BATCH", 1)
    ai = FakeAi()
    ai.fail = {"auth.wait_few"}
    with on.client("administrator") as c:
        c.post(f"{RO}/translate", json={"texts": [WAIT, LINE, SAVE]})
        _work(on, ai)
        assert set(_saved(c)) == {"common.save", "list.line"}
        assert c.get(RO).json()["translating"] is True  # it will be tried again
        on.query("UPDATE core.job SET run_after = :now RETURNING id", now=NOW)
        ai.fail, ai.requests = set(), []
        _work(on, ai)
        assert [[t["key"] for t in r["texts"]] for r in ai.requests] == [["auth.wait_few"]]
        assert c.get(RO).json()["translating"] is False


def test_a_slow_ai_is_stopped_before_the_job_counts_as_dead(
    on: Portal, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert ui_texts.TIME_LIMIT_S < jobs.STALE_AFTER.total_seconds()
    monkeypatch.setattr(ui_texts, "BATCH", 1)
    monkeypatch.setattr(ui_texts, "TIME_LIMIT_S", 1.0)

    class Slow(FakeAi):
        async def translate(self, request_json: str, language: str) -> list[dict[str, str]]:
            if self.requests:
                await asyncio.sleep(60)
            return await super().translate(request_json, language)

    with on.client("administrator") as c:
        c.post(f"{RO}/translate", json={"texts": [SAVE, WAIT]})
        _work(on, Slow())
        assert set(_saved(c)) == {"common.save"}  # what was done is kept
        assert c.get(RO).json()["translating"] is True  # and the rest is tried again


def test_a_missing_key_is_said_in_plain_words(on: Portal) -> None:
    class NoKey(FakeAi):
        async def translate(self, request_json: str, language: str) -> list[dict[str, str]]:
            raise jobs.PermanentJobError("no Anthropic API key is set (ANTHROPIC_API_KEY)")

    with on.client("administrator") as c:
        c.post(f"{RO}/translate", json={"texts": [SAVE]})
        _work(on, NoKey())
        state = c.get(RO).json()
    assert state["error"] == "no Anthropic API key is set (ANTHROPIC_API_KEY)"
    assert state["translating"] is False


def test_greek_wording_can_be_corrected_and_put_back(portal: Portal) -> None:
    el = "/api/v1/ui-languages/el"
    with portal.client("administrator") as c:
        assert _person(c, SAVE, "Φύλαξη", el) == 204
        assert c.get(TEXTS).json()["texts"] == {"el": {"common.save": "Φύλαξη"}, "en": {}}
        assert _person(c, SAVE, None, el) == 204
        assert _person(c, SAVE, None, el) == 204  # already the original: nothing happens
        assert c.get(TEXTS).json()["texts"] == {"el": {}, "en": {}}
        assert c.patch(el, json={"enabled": False}).status_code == 409
        assert c.post(f"{el}/translate", json={"texts": [SAVE]}).status_code == 409
    texts = [a for a in portal.audit() if a["entity"] == "ui_text"]
    assert [a["action"] for a in texts] == ["ui_text.update", "ui_text.restore"]
    assert texts[1]["before"]["text"] == "Φύλαξη" and texts[1]["after"] is None


@pytest.mark.parametrize("text", ["Așteptați", "Așteptați {{cont}} minute", "   "])
def test_a_text_that_would_break_the_screen_is_refused(portal: Portal, text: str) -> None:
    with portal.client("administrator") as c:
        assert _person(c, WAIT, text) == 422
        assert _saved(c) == {}


def test_without_ai_people_can_still_translate(portal: Portal) -> None:
    portal.app.dependency_overrides[get_summary_enabled] = lambda: False
    with portal.client("administrator") as c:
        listed = c.get("/api/v1/ui-languages").json()
        assert listed["ai_enabled"] is False
        assert {"code": "ro", "built_in": False, "enabled": False} in listed["languages"]
        response = c.post(f"{RO}/translate", json={"texts": [SAVE]})
        assert response.status_code == 409 and "off" in response.json()["title"]
        assert _person(c, SAVE, "Salvează") == 204
        assert c.get("/api/v1/ui-languages/xx").status_code == 404
