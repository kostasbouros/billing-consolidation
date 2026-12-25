"""Rules API (phase-7 spec): list, preview before save, save as a new version.

Expected moves for a catch-all routes pattern '.*', worked out by hand from the outcome counts
in tests/fixtures/EXPECTED.md (Phase 2). Routes is tried first, so every 3DT device left after
the id join takes it: unexplained 22, inactive_not_billed 12, template 3, standby 6, once 2, and
the 8 3DT devices matched by vehicle (step 5 only looks at what the rules left). With no
3DT-only device left, the 7 AX-side devices matched by vehicle are ax_only again. matched_id and
ended_line_still_invoiced do not move.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.portal import Portal
from tests.api.test_run_job import _started

CATCH_ALL_MOVES = {
    ("unexplained", "routes"): 22,
    ("inactive_not_billed", "routes"): 12,
    ("template", "routes"): 3,
    ("standby", "routes"): 6,
    ("once", "routes"): 2,
    ("matched_vehicle", "routes"): 8,
    ("matched_vehicle", "ax_only"): 7,
}


def _rule(category: str, pattern: str, **more: Any) -> dict[str, Any]:
    condition = {"field": "3dt_company", "op": "pattern", "value": pattern}
    return {"category": category, "conditions": [condition], **more}


def _published(portal: Portal) -> int:
    run_id = _started(portal)
    assert portal.run_jobs() == 1
    with portal.client("billing_manager") as c:
        assert c.post(f"/api/v1/runs/{run_id}/publish").status_code == 200
    return run_id


def _rules(c: TestClient) -> dict[str, Any]:
    body: dict[str, Any] = c.get("/api/v1/rules").json()
    return body


def _moves(preview: dict[str, Any]) -> dict[tuple[str, str], int]:
    return {(m["from_outcome"], m["to_outcome"]): m["devices"] for m in preview["moves"]}


def test_the_seeded_rules_are_version_1(portal: Portal) -> None:
    with portal.client("auditor") as c:
        body = _rules(c)
    assert body["version"] == 1
    categories = {r["category"] for r in body["rules"]}
    assert categories <= {"routes", "template", "standby", "once", "disregard"}
    assert len(body["rules"]) > 0


def test_previewing_the_current_rules_moves_nothing(portal: Portal) -> None:
    _published(portal)
    with portal.client("billing_manager") as c:
        rules = _rules(c)["rules"]
        preview = c.post("/api/v1/rules/preview", json={"period": "2026-11", "rules": rules})
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["moves"] == []
    assert body["devices"] == []
    assert body["kpis_after"] == body["kpis_before"]


def test_a_catch_all_routes_pattern_moves_the_hand_counted_devices(portal: Portal) -> None:
    run_id = _published(portal)
    with portal.client("billing_manager") as c:
        rules = _rules(c)["rules"] + [_rule("routes", ".*")]
        body = c.post("/api/v1/rules/preview", json={"period": "2026-11", "rules": rules}).json()
    assert body["run_id"] == run_id
    assert _moves(body) == CATCH_ALL_MOVES
    assert len(body["devices"]) == sum(CATCH_ALL_MOVES.values())
    assert body["kpis_after"]["td_only"] == 0  # no 3DT device is left unexplained
    # Preview writes nothing: still one rule set and the run's rows are unchanged.
    assert portal.query("SELECT count(*) FROM core.rule_set")[0][0] == 1
    unexplained = portal.query(
        "SELECT count(*) FROM recon.device_result WHERE run_id = :r AND outcome = 'unexplained'",
        r=run_id,
    )
    assert unexplained[0][0] == 22


def test_saving_makes_a_new_version_and_leaves_the_old_one(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        old = _rules(c)
        rules = old["rules"] + [_rule("once", "^NEW CO$", valid_from="2026-12")]
        saved = c.post(
            "/api/v1/rules", json={"base_version": 1, "note": "New Co bills once", "rules": rules}
        )
        assert saved.status_code == 201, saved.text
        assert saved.json()["version"] == 2
        assert c.get("/api/v1/rules", params={"version": 1}).json()["rules"] == old["rules"]
        latest = _rules(c)
        versions = c.get("/api/v1/rules/versions").json()
    assert latest["version"] == 2
    assert latest["note"] == "New Co bills once"
    added = [r for r in latest["rules"] if r["conditions"][0]["value"] == "^NEW CO$"]
    built_in: dict[str, Any] = {"own_category": None, "applies_to": "all"}
    assert added == [
        _rule("once", "^NEW CO$", valid_from="2026-12", valid_to=None, note=None, **built_in)
    ]
    assert [v["version"] for v in versions] == [2, 1]
    assert [a["action"] for a in portal.audit()].count("rules.save") == 1


def test_the_next_run_uses_the_new_version(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        rules = _rules(c)["rules"]
        c.post("/api/v1/rules", json={"base_version": 1, "note": "same", "rules": rules})
    run_id = _started(portal)
    ((version,),) = portal.query(
        "SELECT s.version FROM recon.recon_run r JOIN core.rule_set s ON s.id = r.rule_set_id"
        " WHERE r.id = :r",
        r=run_id,
    )
    assert version == 2


def test_an_invalid_pattern_is_refused_with_its_position(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        rules = _rules(c)["rules"]
        rules = rules + [_rule("routes", "([unclosed")]
        body = {"base_version": 1, "note": "bad", "rules": rules}
        saved = c.post("/api/v1/rules", json=body)
        preview = c.post("/api/v1/rules/preview", json={"period": "2026-11", "rules": rules})
    assert saved.status_code == 422
    assert f"rule {len(rules)}" in saved.json()["title"]
    assert preview.status_code == 422
    assert portal.query("SELECT count(*) FROM core.rule_set")[0][0] == 1


def test_saving_on_a_stale_version_is_refused(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        rules = _rules(c)["rules"]
        assert (
            c.post(
                "/api/v1/rules", json={"base_version": 1, "note": "a", "rules": rules}
            ).status_code
            == 201
        )
        stale = c.post("/api/v1/rules", json={"base_version": 1, "note": "b", "rules": rules})
    assert stale.status_code == 409


def test_preview_needs_a_published_run_of_the_month(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        rules = _rules(c)["rules"]
        preview = c.post("/api/v1/rules/preview", json={"period": "2026-11", "rules": rules})
    assert preview.status_code == 409


def test_the_seeded_rules_read_as_company_conditions(portal: Portal) -> None:
    with portal.client("auditor") as c:
        rules = _rules(c)["rules"]
    for rule in rules:
        (condition,) = rule["conditions"]
        assert condition["field"] == "3dt_company"
        assert condition["op"] == ("is" if rule["category"] == "disregard" else "pattern")
        assert condition["value"]


def test_a_saved_rule_comes_back_with_its_conditions(portal: Portal) -> None:
    conditions = [
        {"field": "customer", "op": "is", "value": "ACME"},
        {"field": "product", "op": "contains", "value": "SFM"},
    ]
    with portal.client("billing_manager") as c:
        old = _rules(c)["rules"]
        rules = [*old, {"category": "once", "conditions": conditions}]
        body = {"base_version": 1, "note": "two conditions", "rules": rules}
        assert c.post("/api/v1/rules", json=body).status_code == 201
        assert [r["conditions"] for r in _rules(c)["rules"]][-1] == conditions
        assert c.get("/api/v1/rules", params={"version": 1}).json()["rules"] == old
    # The version of the portal before this one would read this rule as matching nothing.
    ((pattern,),) = portal.query("SELECT pattern FROM core.rule WHERE conditions IS NOT NULL")
    assert pattern == "(?!)"


def test_a_disregarded_name_is_saved_without_the_spaces_around_it(portal: Portal) -> None:
    name = {"field": "3dt_company", "op": "is", "value": " ACME "}
    rules = [{"category": "disregard", "conditions": [name]}]
    with portal.client("billing_manager") as c:
        body = {"base_version": 1, "note": "spaces", "rules": rules}
        assert c.post("/api/v1/rules", json=body).status_code == 201
        assert _rules(c)["rules"][0]["conditions"] == [name | {"value": "ACME"}]


SFM = {"field": "product", "op": "is", "value": "SFM"}


def test_a_rule_on_the_product_reaches_the_devices_without_a_match(portal: Portal) -> None:
    """The moved devices are the unexplained and inactive ones the Devices list has as SFM."""
    run_id = _published(portal)
    with portal.client("billing_manager") as c:
        rules = [*_rules(c)["rules"], {"category": "once", "conditions": [SFM]}]
        body = c.post("/api/v1/rules/preview", json={"period": "2026-11", "rules": rules}).json()
    assert body["kpis_after"]["matched"] == body["kpis_before"]["matched"]
    listed = portal.query(
        "SELECT outcome, count(*) FROM recon.device_result WHERE run_id = :r"
        " AND product_info = 'SFM' AND outcome IN ('unexplained', 'inactive_not_billed')"
        " GROUP BY outcome",
        r=run_id,
    )
    moves = _moves(body)
    assert listed
    assert {(o, "once"): n for o, n in listed}.items() <= moves.items()


@pytest.mark.parametrize(
    "bad",
    [
        {"category": "once", "conditions": []},
        {"category": "once", "conditions": [SFM | {"value": "  "}]},
        {"category": "once", "conditions": [SFM | {"op": "pattern"}]},
        {
            "category": "once",
            "conditions": [{"field": "3dt_company", "op": "pattern", "value": ""}],
        },
        {"category": "disregard", "conditions": [SFM]},
        {"category": "disregard", "conditions": [SFM | {"field": "3dt_company", "op": "contains"}]},
        {"category": "disregard", "conditions": [SFM | {"field": "3dt_company", "value": " "}]},
    ],
)
def test_a_rule_that_cannot_work_is_refused_with_its_number(
    portal: Portal, bad: dict[str, Any]
) -> None:
    with portal.client("billing_manager") as c:
        body = {"base_version": 1, "note": "bad", "rules": [_rule("once", "X"), bad]}
        saved = c.post("/api/v1/rules", json=body)
    assert saved.status_code == 422, saved.text
    assert saved.json()["title"].startswith("rule 2: ")
