"""Categories made by users (ADR 0016): saved with the rules, previewed, stored by a run.

Expected counts are typed by hand from tests/fixtures/EXPECTED.md, section "Own categories".
"""

import asyncio
import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_builder_enabled
from app.dashboards.proposals import LookUp
from app.db.models import ReconRun
from app.db.proposals import look_up
from tests.api.portal import Portal
from tests.api.test_exports_api import _csv, _xlsx
from tests.api.test_results_api import _all
from tests.api.test_rules_api import _moves, _published, _rules
from tests.api.test_run_job import _started

# The anonymised name of customer 542655552.
CUSTOMER = "TTOTHON ΒΑΨΒΧΝΜΖΓ & ΙΡΖΤΧΦΥΟΖΗΠ ΒΦΥΥΗΑΟΖΘΡΜΠ ΤΕΜΥΘΗΟΦΛΦΧ ΗΖ"
GROUP = {"key": "group", "name_el": "Όμιλος", "name_en": "Group"}
DEMO = {"key": "demo", "name_el": "Μονάδες demo", "name_en": "Demo units"}


def _own(key: str = "group", value: str = CUSTOMER, **more: Any) -> dict[str, Any]:
    condition = {"field": "customer", "op": "is", "value": value}
    return {"category": "own", "own_category": key, "conditions": [condition], **more}


def _save(
    c: TestClient,
    categories: list[dict[str, str]],
    own: list[dict[str, Any]],
    base: int = 1,
) -> Any:
    kept = [r for r in _rules(c)["rules"] if r["category"] != "own"]
    return c.post(
        "/api/v1/rules",
        json={
            "base_version": base,
            "note": "own categories",
            "categories": categories,
            "rules": [*kept, *own],
        },
    )


def _known(c: TestClient) -> dict[str, dict[str, Any]]:
    return {r["key"]: r for r in c.get("/api/v1/rule-categories").json()}


def test_a_category_and_its_rule_are_saved_together_and_kept_per_version(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        first = _save(c, [DEMO, GROUP], [_own(), _own("demo", "ACME", applies_to="no_match")])
        assert first.status_code == 201, first.text
        assert _save(c, [GROUP, DEMO], [_own()], base=2).status_code == 201
        old = c.get("/api/v1/rules", params={"version": 2}).json()
        new = _rules(c)
        seeded = c.get("/api/v1/rules", params={"version": 1}).json()
    assert seeded["categories"] == []
    assert old["categories"] == [DEMO, GROUP]
    assert new["categories"] == [GROUP, DEMO]
    own = [r for r in old["rules"] if r["category"] == "own"]
    assert [(r["own_category"], r["applies_to"]) for r in own] == [
        ("group", "all"),
        ("demo", "no_match"),
    ]
    assert own[0]["conditions"] == _own()["conditions"]
    # The version of the portal before this one would read such a rule as matching nothing.
    patterns = portal.query("SELECT DISTINCT pattern FROM core.rule WHERE category = 'own'")
    assert patterns == [("(?!)",)]


@pytest.mark.parametrize(("applies_to", "devices"), [("all", 44), ("no_match", 10)])
def test_the_preview_counts_devices_per_category_and_match_pct_stays(
    portal: Portal, applies_to: str, devices: int
) -> None:
    _published(portal)
    with portal.client("billing_manager") as c:
        body = c.post(
            "/api/v1/rules/preview",
            json={
                "period": "2026-11",
                "categories": [GROUP, DEMO],
                "rules": [*_rules(c)["rules"], _own(applies_to=applies_to)],
            },
        ).json()
    assert body["categories"] == [
        {"key": "group", "before": 0, "after": devices},
        {"key": "demo", "before": 0, "after": 0},
    ]
    assert _moves(body) == {("unexplained", "own_category"): 6, ("ax_only", "own_category"): 4}
    before, after = body["kpis_before"], body["kpis_after"]
    assert (after["td_only"], after["ax_only"], after["own_category"]) == (16, 8, 10)
    for same in ("td_units", "ax_units", "matched", "name_matched", "match_pct"):
        assert after[same] == before[same]
    assert portal.query("SELECT count(*) FROM core.rule_category") == [(0,)]


def test_a_run_stores_the_category_and_publishing_opens_no_case_for_it(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        assert _save(c, [GROUP], [_own()]).status_code == 201
    run_id = _published(portal)
    stored = portal.query(
        "SELECT d.outcome, count(*) FROM recon.device_result d"
        " JOIN core.rule_category c ON c.id = d.category_id AND c.key = 'group'"
        " WHERE d.run_id = :r GROUP BY d.outcome",
        r=run_id,
    )
    assert dict(stored) == {
        "matched_id": 22,
        "matched_vehicle": 10,
        "own_category": 10,
        "inactive_not_billed": 2,
    }
    customer = portal.query(
        "SELECT own_category, unexplained, ax_only, gap, flag FROM recon.customer_result"
        " WHERE run_id = :r AND customer_key = '542655552' AND customer_from_ax",
        r=run_id,
    )
    assert customer == [(10, 0, 0, 0, "own_category")]
    assert portal.query("SELECT count(*) FROM core.review_case") == [(16,)]
    assert portal.query(
        "SELECT count(*) FROM core.review_case r JOIN recon.device_result d"
        " ON d.device_key = r.subject_key AND d.run_id = :r WHERE d.outcome = 'own_category'",
        r=run_id,
    ) == [(0,)]
    with portal.client("viewer") as c:
        ((point),) = c.get("/api/v1/trends").json()
    assert (point["own_category"], point["td_only"], point["match_pct"]) == (10, 16, 66.88)


def test_an_active_unit_on_no_invoice_is_listed_under_its_category(portal: Portal) -> None:
    """The 9 Active units on neither side are all of a disregarded company (EXPECTED.md, Phase 2),
    so without the disregard list a rule on their status takes all 9."""
    unit = {"field": "unit_status", "op": "is", "value": "Active"}
    with portal.client("billing_manager") as c:
        rules = [r for r in _rules(c)["rules"] if r["category"] != "disregard"]
        body = {
            "base_version": 1,
            "note": "active units",
            "categories": [GROUP],
            "rules": [*rules, _own() | {"conditions": [unit]}],
        }
        assert c.post("/api/v1/rules", json=body).status_code == 201
    run_id = _started(portal)
    portal.run_jobs()
    rows = portal.query(
        "SELECT a.finding, c.key, count(*) FROM recon.active_unit_finding a"
        " LEFT JOIN core.rule_category c ON c.id = a.category_id WHERE a.run_id = :r"
        " GROUP BY a.finding, c.key",
        r=run_id,
    )
    assert rows == [("own_category", "group", 9)]
    with portal.client("billing_manager") as c:
        findings = _all(c, f"/api/v1/runs/{run_id}/active-findings?finding=own_category")
    assert [f["category"] for f in findings] == ["group"] * 9


def test_a_rename_shows_for_past_versions_too(portal: Portal) -> None:
    renamed = GROUP | {"name_el": "Νέος όμιλος", "name_en": "New group"}
    with portal.client("billing_manager") as c:
        assert _save(c, [GROUP], [_own()]).status_code == 201
        assert _save(c, [renamed], [_own()], base=2).status_code == 201
        assert c.get("/api/v1/rules", params={"version": 2}).json()["categories"] == [renamed]


def test_a_dropped_category_is_not_in_use_but_keeps_its_name(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        assert _save(c, [GROUP, DEMO], [_own()]).status_code == 201
        assert _save(c, [DEMO], [], base=2).status_code == 201
    with portal.client("viewer") as c:
        known = _known(c)
    assert known == {"group": GROUP | {"in_use": False}, "demo": DEMO | {"in_use": True}}


def test_a_stale_save_renames_nothing(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        assert _save(c, [GROUP], [_own()]).status_code == 201
        assert _save(c, [GROUP | {"name_en": "Other"}], [_own()], base=1).status_code == 409
        assert _known(c)["group"]["name_en"] == "Group"


def test_names_are_trimmed(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        spaced = GROUP | {"name_el": "  Όμιλος ", "name_en": " Group  "}
        assert _save(c, [spaced], [_own()]).status_code == 201
        assert _rules(c)["categories"] == [GROUP]


BUILT_IN = _own() | {"category": "once", "own_category": None}


@pytest.mark.parametrize(
    ("categories", "rule", "says"),
    [
        ([GROUP], _own("gone"), "category"),
        ([GROUP], _own() | {"own_category": None}, "category"),
        ([GROUP | {"name_en": "  "}], _own(), "name"),
        ([GROUP | {"name_el": "x" * 81}], _own(), "name"),
        ([GROUP, DEMO | {"name_en": "gróup"}], _own(), "name"),
        ([GROUP, DEMO | {"key": "group"}], _own(), "category"),
        ([GROUP], BUILT_IN | {"applies_to": "no_match"}, "applies"),
        ([GROUP], _own() | {"category": "once"}, "category"),
        ([GROUP], _own() | {"conditions": []}, "no condition"),
    ],
)
def test_categories_that_cannot_work_are_refused(
    portal: Portal, categories: list[dict[str, str]], rule: dict[str, Any], says: str
) -> None:
    with portal.client("billing_manager") as c:
        saved = _save(c, categories, [rule])
        body = {"period": "2026-11", "categories": categories, "rules": [rule]}
        preview = c.post("/api/v1/rules/preview", json=body)
    assert (saved.status_code, preview.status_code) == (422, 422)
    assert says in saved.json()["title"]
    assert portal.query("SELECT count(*) FROM core.rule_category") == [(0,)]


def test_at_most_50_categories(portal: Portal) -> None:
    many = [{"key": f"c{i}", "name_el": f"Κ{i}", "name_en": f"C{i}"} for i in range(51)]
    with portal.client("billing_manager") as c:
        assert _save(c, many, []).status_code == 422
        assert _save(c, many[:50], []).status_code == 201


def test_names_and_values_stay_out_of_the_audit_log(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        assert _save(c, [GROUP], [_own()]).status_code == 201
    (row,) = [a for a in portal.audit() if a["action"] == "rules.save"]
    assert row["after"]["categories"] == 1
    text = json.dumps(row, ensure_ascii=False)
    assert GROUP["name_el"] not in text
    assert GROUP["name_en"] not in text
    assert CUSTOMER not in text


def test_devices_are_listed_and_filtered_by_category(portal: Portal) -> None:
    before = _published(portal)  # stored without any category
    with portal.client("billing_manager") as c:
        assert _save(c, [GROUP], [_own()]).status_code == 201
        run_id = c.post("/api/v1/runs", json={"period": "2026-11"}).json()["run_id"]
        portal.run_jobs()
        url = f"/api/v1/runs/{run_id}/devices"
        in_group = _all(c, f"{url}?category=group")
        others = _all(c, f"{url}?blank=category")
        moved = _all(c, f"{url}?category=group&outcome=own_category")
        assert _all(c, f"{url}?category=nothing") == []
        assert c.get(f"{url}?category=group&blank=category").status_code == 422
        old = _all(c, f"/api/v1/runs/{before}/devices")
        customers = _all(c, f"/api/v1/runs/{run_id}/customers")
    assert (len(in_group), len(others), len(moved)) == (44, 144, 10)  # 188 devices in all
    assert {d["category"] for d in in_group} == {"group"}
    assert {d["category"] for d in [*others, *old]} == {None}
    (group,) = [r for r in customers if r["customer_key"] == "542655552"]
    assert group["outcomes"]["own_category"] == 10
    assert group["flag"] == "own_category"


def test_an_excel_list_can_be_filtered_by_category(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        assert _save(c, [GROUP], [_own()]).status_code == 201
        run_id = _published(portal)
        started = c.post(
            f"/api/v1/runs/{run_id}/list-exports",
            json={"list": "unmatched", "filters": {"category": "group"}},
        )
        assert started.status_code == 202, started.text
        portal.run_jobs()
        done = c.get(f"/api/v1/exports/{started.json()['export_id']}").json()
    # The 3DT side only: the 6 that were unexplained. The 4 AX ones are on no invoice, and the 2
    # inactive ones are in no figure.
    assert done["rows"] == 6


def _in_two_groups(portal: Portal, c: TestClient) -> int:
    """A run where customer 542655552 is in "group"; "demo" has a rule that reaches nothing."""
    assert _save(c, [GROUP, DEMO], [_own(), _own("demo", "ACME")]).status_code == 201
    run_id: int = c.post("/api/v1/runs", json={"period": "2026-11"}).json()["run_id"]
    portal.run_jobs()
    return run_id


def _widget(c: TestClient, run_id: int, **config: Any) -> dict[str, Any]:
    widget = {"id": "w", "type": "measure", "version": 1, "config": config}
    answer = c.post(f"/api/v1/runs/{run_id}/widget-data", json={"widgets": [widget]})
    (result,) = answer.json()["results"]
    return dict(result)


def test_a_widget_split_by_category_counts_by_hand_and_the_rest_is_blank(portal: Portal) -> None:
    portal.app.dependency_overrides[get_builder_enabled] = lambda: True
    _published(portal)
    with portal.client("billing_manager") as c:
        run_id = _in_two_groups(portal, c)
        split = {
            key: _widget(c, run_id, measure=key, break_down_by="category")["data"]
            for key in ("devices", "td_devices", "matched", "ax_only")
        }
        alone = _widget(c, run_id, measure="devices", filters={"category": "group"})["data"]
        refused = _widget(c, run_id, measure="connections", break_down_by="category")
        url = f"/api/v1/runs/{run_id}/devices"
        assert len(_all(c, f"{url}?category=group")) == 44
    # 22 + 10 matched, 6 + 4 moved, 2 inactive (EXPECTED.md, "Own categories"), of 188.
    first = split["devices"]["rows"]
    assert first == [
        {"key": "group", "label": "Group", "kind": "value", "count": 44},
        {"key": None, "label": None, "kind": "blank", "count": 144},
    ]
    assert split["devices"]["parts_add_up"] is True
    assert [r["kind"] for r in split["ax_only"]["rows"]] == ["blank"]  # its 4 moved
    for data in split.values():
        assert sum(r["count"] for r in data["rows"]) == data["value"]
    assert alone["value"] == 44
    assert alone["opens"]["filters"] == {"category": "group"}
    assert (refused["status"], refused["reason"]) == ("invalid", "breakdown_not_allowed")


def test_a_category_is_looked_up_by_either_name(portal: Portal) -> None:
    _published(portal)
    with portal.client("billing_manager") as c:
        run_id = _in_two_groups(portal, c)

    async def look(text: str) -> Any:
        async with portal.sm() as db:
            run = await db.get_one(ReconRun, run_id)
            name = LookUp(dimension="category", text=text)
            return await look_up(db, run, [("devices", name)])

    for text in ("group", "ΟΜΙΛΟΣ"):
        ((found),) = asyncio.run(look(text))
        assert (found["key"], found["options"]) == (
            "group",
            [{"key": "group", "label": "Group", "devices": 44}],
        ), text


def test_every_export_shows_the_category(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        assert _save(c, [GROUP], [_own()]).status_code == 201
        run_id = _published(portal)
        devices = _csv(portal, c, run_id, "devices", "all")
        customers = _csv(portal, c, run_id, "customers", "all")
        book, _ = _xlsx(portal, c, run_id, region="all")
    assert sum(row[-1] == "Group" for row in devices) == 44
    ((moved),) = [row[-1] for row in customers if row[:2] == ["542655552", "true"]]
    assert moved == "10"
    rows = [[c.value for c in row] for row in book["By category"].iter_rows()]
    counted = {k: v for k, v in zip(rows[0], rows[1], strict=True) if v}
    assert len(rows) == 2
    assert counted == {  # EXPECTED.md, "Own categories"
        "category": "Group",
        "matched_id": 22,
        "matched_vehicle": 10,
        "inactive_not_billed": 2,
        "own_category": 10,
        "Total": 44,
    }
    summary = {r[0].value: r[1].value for r in book["Summary"].iter_rows(min_row=2)}
    assert summary["own_category (3DT devices)"] == 6
    assert summary["own_category (AX devices)"] == 4
