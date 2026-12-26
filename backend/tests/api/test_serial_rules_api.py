"""Rules on a serial number through the API (ADR 0019): saved, previewed, refused."""

import json
from typing import Any

import pytest

from tests.api.portal import Portal
from tests.api.test_own_categories_api import GROUP, _own, _save
from tests.api.test_rules_api import _moves, _published, _rules


def _listed(value: str, field: str = "serial") -> dict[str, Any]:
    return _own(conditions=[{"field": field, "op": "one_of", "value": value}])


def _keys(portal: Portal, run_id: int, outcome: str, count: int) -> list[str]:
    rows = portal.query(
        "SELECT device_key FROM recon.device_result WHERE run_id = :r AND outcome = :o"
        " ORDER BY device_key LIMIT :n",
        r=run_id,
        o=outcome,
        n=count,
    )
    assert len(rows) == count
    return [key for (key,) in rows]


@pytest.mark.parametrize(
    ("field", "reached", "moves"),
    [
        ("serial", 6, {("unexplained", "own_category"): 2, ("ax_only", "own_category"): 1}),
        ("3dt_serial", 5, {("unexplained", "own_category"): 2}),
        ("ax_serial", 4, {("ax_only", "own_category"): 1}),
    ],
)
def test_the_preview_of_a_pasted_list_moves_its_devices_without_a_match(
    portal: Portal, field: str, reached: int, moves: dict[tuple[str, str], int]
) -> None:
    """The list holds 2 Unexplained, 1 AX only and 3 matched devices."""
    run_id = _published(portal)
    listed = [
        *_keys(portal, run_id, "unexplained", 2),
        *_keys(portal, run_id, "ax_only", 1),
        *_keys(portal, run_id, "matched_id", 3),
    ]
    rule = _listed("\n".join(f" {key} " for key in listed), field)
    with portal.client("billing_manager") as c:
        rules = [*_rules(c)["rules"], rule]
        body = c.post(
            "/api/v1/rules/preview",
            json={"period": "2026-11", "categories": [GROUP], "rules": rules},
        ).json()
    assert body["categories"] == [{"key": "group", "before": 0, "after": reached}]
    assert _moves(body) == moves


def test_a_full_list_is_saved_and_kept_out_of_the_audit_log(portal: Portal) -> None:
    value = "\n".join(str(860_120_000_000_000 + n) for n in range(1000))
    with portal.client("billing_manager") as c:
        assert _save(c, [GROUP], [_listed(value)]).status_code == 201
        saved = [r for r in _rules(c)["rules"] if r["category"] == "own"]
    assert saved[0]["conditions"] == [{"field": "serial", "op": "one_of", "value": value}]
    (row,) = [a for a in portal.audit() if a["action"] == "rules.save"]
    assert "860120" not in json.dumps(row)


@pytest.mark.parametrize(
    ("condition", "reason"),
    [
        (
            {"field": "serial", "op": "one_of", "value": "\n".join(str(n) for n in range(1001))},
            "a list has more than 1000 serial numbers",
        ),
        (
            {"field": "serial", "op": "is", "value": "3.56938E+14"},
            "a serial number was shortened by Excel; paste it as text",
        ),
        (
            {"field": "customer", "op": "one_of", "value": "ACME"},
            "a list can only test a serial number",
        ),
        (
            {"field": "customer", "op": "is", "value": "A" * 501},
            "a value has more than 500 characters",
        ),
        (
            {"field": "serial", "op": "is", "value": "8" * 501},
            "a value has more than 500 characters",
        ),
    ],
)
def test_a_serial_rule_that_cannot_work_is_refused_with_its_number(
    portal: Portal, condition: dict[str, str], reason: str
) -> None:
    with portal.client("billing_manager") as c:
        body = {
            "base_version": 1,
            "note": "bad",
            "categories": [GROUP],
            "rules": [_own(conditions=[condition])],
        }
        refused = c.post("/api/v1/rules", json=body)
    assert (refused.status_code, refused.json().get("title")) == (422, f"rule 1: {reason}")
