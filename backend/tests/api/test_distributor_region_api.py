"""The region of a distributor (ADR 0018): kept on the list, tested by rules, used by a run.

By hand, from the rows of test_distributors_api: K1 is on Kenya's invoice and matched, P1 is on
PNG's and unexplained, Z9 is in AX only, U1 is only in the unit listing.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.portal import Portal
from tests.api.test_distributors_api import _add, _set
from tests.api.test_distributors_api import two_distributors as two_distributors
from tests.api.test_rules_api import _moves, _rules
from tests.api.test_several_files import _run

ABROAD = {"key": "abroad", "name_el": "Εξωτερικό", "name_en": "Billed abroad"}
RULE = {
    "category": "own",
    "own_category": "abroad",
    "applies_to": "td_only",
    "conditions": [{"field": "distributor_region", "op": "is", "value": "PACIFIC"}],
}


def _regions(c: TestClient) -> dict[str, str | None]:
    return {d["name"]: d["region"] for d in c.get("/api/v1/distributors").json()}


def _change(c: TestClient, distributor_id: int, **body: Any) -> Any:
    return c.patch(f"/api/v1/distributors/{distributor_id}", json=body)


def test_a_region_is_added_changed_kept_and_cleared(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        made = c.post("/api/v1/distributors", json={"name": "PNG", "region": "  Papua   NG "})
        assert (made.status_code, made.json()["region"]) == (201, "Papua NG")
        png = made.json()["id"]
        _add(c, "Kenya")
        assert _regions(c) == {"Kenya": None, "PNG": "Papua NG"}
        assert _change(c, png, name="PNG", region="Pacific").json()["region"] == "Pacific"
        assert _change(c, png, name="PNG Ltd").json()["region"] == "Pacific"  # not sent: kept
        assert _change(c, png, name="PNG Ltd", region="x" * 101).status_code == 422
        for blank in (None, "  "):
            assert _change(c, png, name="PNG Ltd", region="Pacific").status_code == 200
            assert _change(c, png, name="PNG Ltd", region=blank).json()["region"] is None
    with portal.client("analyst") as c:
        assert _change(c, png, name="PNG Ltd", region="Pacific").status_code == 403


def test_a_distributor_brought_back_keeps_its_region_unless_another_is_given(
    portal: Portal, two_distributors: dict[str, int]
) -> None:
    png = two_distributors["PNG"]
    with portal.client("billing_manager") as c:
        _set(c, two_distributors["second"], png)
        _change(c, png, name="PNG", region="Pacific")
        assert c.delete(f"/api/v1/distributors/{png}").json() == {"kept": True}
        assert _add(c, "PNG") == png
        assert _regions(c)["PNG"] == "Pacific"
        c.delete(f"/api/v1/distributors/{png}")
        c.post("/api/v1/distributors", json={"name": "PNG", "region": "Oceania"})
        assert _regions(c)["PNG"] == "Oceania"


def test_a_changed_region_is_audited_without_its_text(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        d = _add(c, "Kenya")
        _change(c, d, name="Kenya", region="Africa")
        _change(c, d, name="Nairobi", region="Africa")
        _change(c, d, name="Kenya", region="East Africa")
    rows = [r for r in portal.audit() if r["entity"] == "distributor"]
    assert [r["action"] for r in rows] == [
        "distributor.create",
        "distributor.region",
        "distributor.rename",
        "distributor.rename",
        "distributor.region",
    ]
    assert "Africa" not in str(rows)


@pytest.fixture
def with_regions(portal: Portal, two_distributors: dict[str, int]) -> dict[str, int]:
    ids = two_distributors
    with portal.client("billing_manager") as c:
        _set(c, ids["first"], ids["Kenya"])
        _set(c, ids["second"], ids["PNG"])
        _change(c, ids["Kenya"], name="Kenya", region="Pacific")
        _change(c, ids["PNG"], name="PNG", region="Pacific")
    return ids


def _publish(portal: Portal, run_id: int) -> None:
    with portal.client("billing_manager") as c:
        response = c.post(f"/api/v1/runs/{run_id}/publish")
        assert response.status_code == 200, response.text


def _outcomes(portal: Portal, run_id: int) -> dict[str, tuple[str, str | None]]:
    rows = portal.query(
        "SELECT d.device_key, d.outcome, c.key FROM recon.device_result d"
        " LEFT JOIN core.rule_category c ON c.id = d.category_id WHERE d.run_id = :r",
        r=run_id,
    )
    return {key: (outcome, category) for key, outcome, category in rows}


def test_the_region_decides_the_outcome_as_the_preview_said_and_opens_no_case(
    portal: Portal, with_regions: dict[str, int]
) -> None:
    before = _run(portal)
    _publish(portal, before["id"])
    assert _outcomes(portal, before["id"]) == {
        "K1": ("matched_id", None),
        "P1": ("unexplained", None),
        "Z9": ("ax_only", None),
    }
    with portal.client("billing_manager") as c:
        rules = [*_rules(c)["rules"], RULE]
        draft = {"categories": [ABROAD], "rules": rules}
        preview = c.post("/api/v1/rules/preview", json={"period": "2026-11", **draft}).json()
        assert _moves(preview) == {("unexplained", "own_category"): 1}
        saved = c.post("/api/v1/rules", json={"base_version": 1, "note": "abroad", **draft})
        assert saved.status_code == 201, saved.text
    after = _run(portal, "again")
    assert _outcomes(portal, after["id"]) == {
        "K1": ("matched_id", None),
        "P1": ("own_category", "abroad"),
        "Z9": ("ax_only", None),
    }
    # The distributors are still stored beside the results.
    assert dict(
        portal.query(
            "SELECT device_key, distributor_id FROM recon.device_result WHERE run_id = :r",
            r=after["id"],
        )
    ) == {"K1": with_regions["Kenya"], "P1": with_regions["PNG"], "Z9": None}


def test_publishing_opens_no_case_for_a_device_its_region_explains(
    portal: Portal, with_regions: dict[str, int]
) -> None:
    with portal.client("billing_manager") as c:
        rules = [*_rules(c)["rules"], RULE]
        c.post(
            "/api/v1/rules",
            json={"base_version": 1, "note": "abroad", "categories": [ABROAD], "rules": rules},
        )
    _publish(portal, _run(portal)["id"])
    assert portal.query("SELECT count(*) FROM core.review_case WHERE subject_key = 'P1'") == [(0,)]


def test_a_distributor_without_a_region_leaves_its_devices_unexplained(
    portal: Portal, with_regions: dict[str, int]
) -> None:
    with portal.client("billing_manager") as c:
        _change(c, with_regions["PNG"], name="PNG", region=None)
        rules = [*_rules(c)["rules"], RULE]
        c.post(
            "/api/v1/rules",
            json={"base_version": 1, "note": "abroad", "categories": [ABROAD], "rules": rules},
        )
    assert _outcomes(portal, _run(portal)["id"])["P1"] == ("unexplained", None)
