"""Distributors on the screens and in the reports (ADR 0017): the run of test_distributors_api.

By hand: K1 is on Kenya's invoice and matched, P1 is on PNG's and unexplained, Z9 is in AX only and
has none. U1 is only in the unit listing, which is PNG's.
"""

import asyncio
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_builder_enabled
from app.dashboards.proposals import LookUp
from app.db.models import ReconRun
from app.db.proposals import look_up
from tests.api.portal import Portal
from tests.api.test_distributors_api import _set
from tests.api.test_distributors_api import two_distributors as two_distributors
from tests.api.test_exports_api import _csv, _xlsx
from tests.api.test_own_categories_api import _widget
from tests.api.test_reporting_views import _as_reporting, _columns
from tests.api.test_results_api import _all
from tests.api.test_several_files import _run


@pytest.fixture
def run_id(portal: Portal, two_distributors: dict[str, int]) -> int:
    ids = two_distributors
    with portal.client("analyst") as c:
        _set(c, ids["first"], ids["Kenya"])
        _set(c, ids["second"], ids["PNG"])
        _set(c, ids["units"], ids["PNG"])
    return int(_run(portal)["id"])


def _keys(c: TestClient, run_id: int, query: str) -> list[str]:
    return sorted(d["device_key"] for d in _all(c, f"/api/v1/runs/{run_id}/devices?{query}"))


def test_devices_are_listed_and_filtered_by_distributor(
    portal: Portal, two_distributors: dict[str, int], run_id: int
) -> None:
    kenya, png = two_distributors["Kenya"], two_distributors["PNG"]
    with portal.client("viewer") as c:
        assert c.get(f"/api/v1/runs/{run_id}/devices").status_code == 404  # not published
    with portal.client("analyst") as c:
        rows = _all(c, f"/api/v1/runs/{run_id}/devices?limit=2")
        assert {d["device_key"]: d["distributor_id"] for d in rows} == {
            "K1": kenya,
            "P1": png,
            "Z9": None,
        }
        assert _keys(c, run_id, f"distributor={kenya}") == ["K1"]
        assert _keys(c, run_id, "blank=distributor") == ["Z9"]
        for unknown in ("999", "x"):
            assert _keys(c, run_id, f"distributor={unknown}") == []
        both = f"/api/v1/runs/{run_id}/devices?distributor={png}&blank=distributor"
        assert c.get(both).status_code == 422
        (unit,) = _all(c, f"/api/v1/runs/{run_id}/active-findings")
        assert (unit["device_key"], unit["distributor_id"]) == ("U1", png)


def test_a_customer_has_the_distributors_of_its_devices(
    portal: Portal, two_distributors: dict[str, int], run_id: int
) -> None:
    with portal.client("analyst") as c:
        devices = _all(c, f"/api/v1/runs/{run_id}/devices")
        customers = _all(c, f"/api/v1/runs/{run_id}/customers")
    given = {(r["customer_key"], r["customer_from_ax"]): r["distributors"] for r in customers}
    by_hand: dict[tuple[str, bool], list[int]] = {}
    for d in devices:
        at = by_hand.setdefault((d["customer_key"], d["customer_from_ax"]), [])
        if d["distributor_id"] is not None:
            at.append(d["distributor_id"])
    assert given == {k: sorted(v) for k, v in by_hand.items()}
    assert sorted(x for v in given.values() for x in v) == sorted(
        [two_distributors["Kenya"], two_distributors["PNG"]]
    )


def test_a_widget_split_by_distributor_adds_up_and_equals_its_list(
    portal: Portal, two_distributors: dict[str, int], run_id: int
) -> None:
    portal.app.dependency_overrides[get_builder_enabled] = lambda: True
    kenya, png = str(two_distributors["Kenya"]), str(two_distributors["PNG"])
    with portal.client("analyst") as c:
        split = _widget(c, run_id, measure="devices", break_down_by="distributor", sort="label")
        alone = _widget(c, run_id, measure="devices", filters={"distributor": kenya})["data"]
        refused = _widget(c, run_id, measure="connections", break_down_by="distributor")
        for row in split["data"]["rows"]:
            query = f"distributor={row['key']}" if row["key"] else "blank=distributor"
            assert len(_keys(c, run_id, f"{query}&list=in_figures")) == row["count"]
        found = c.post(
            f"/api/v1/runs/{run_id}/filter-values", json={"dimension": "distributor"}
        ).json()
    assert split["data"]["rows"] == [
        {"key": kenya, "label": "Kenya", "kind": "value", "count": 1},
        {"key": png, "label": "PNG", "kind": "value", "count": 1},
        {"key": None, "label": None, "kind": "blank", "count": 1},
    ]
    assert (split["data"]["value"], split["data"]["parts_add_up"]) == (3, True)
    assert (alone["value"], alone["opens"]["filters"]) == (1, {"distributor": kenya})
    assert (refused["status"], refused["reason"]) == ("invalid", "breakdown_not_allowed")
    assert ([v["label"] for v in found["values"]], found["blank"]) == (["Kenya", "PNG"], 1)


def test_the_ai_names_a_distributor_and_never_its_number(
    portal: Portal, two_distributors: dict[str, int], run_id: int
) -> None:
    kenya = str(two_distributors["Kenya"])

    async def look(text: str) -> Any:
        async with portal.sm() as db:
            run = await db.get_one(ReconRun, run_id)
            return await look_up(db, run, [("devices", LookUp(dimension="distributor", text=text))])

    assert asyncio.run(look("kenya"))[0]["key"] == kenya
    assert asyncio.run(look(kenya))[0]["options"] == []


def test_every_export_names_the_distributor_last(
    portal: Portal, two_distributors: dict[str, int], run_id: int
) -> None:
    with portal.client("billing_manager") as c:
        # A file still has it, so it is only hidden: the month keeps it, marked.
        assert c.delete(f"/api/v1/distributors/{two_distributors['PNG']}").json()["kept"]
        devices = _csv(portal, c, run_id, "devices", "all")
        customers = _csv(portal, c, run_id, "customers", "all")
        units = _csv(portal, c, run_id, "active-findings", "all")
        book, _ = _xlsx(portal, c, run_id, region="all")
        started = c.post(
            f"/api/v1/runs/{run_id}/list-exports",
            json={"list": "invoiced", "filters": {"distributor": str(two_distributors["Kenya"])}},
        )
        portal.run_jobs()
        done = c.get(f"/api/v1/exports/{started.json()['export_id']}").json()
    assert devices[0][-1] == "distributor_name"
    named = {"K1": "Kenya", "P1": "PNG (removed)", "Z9": ""}
    assert {r[0]: r[-1] for r in devices[1:]} == named
    assert customers[0][-1] == "distributor_names"
    in_cells = [n for r in customers[1:] for n in r[-1].split("; ") if n]
    assert sorted(in_cells) == ["Kenya", "PNG (removed)"]
    assert [(r[0], r[-1]) for r in units[1:]] == [("U1", "PNG (removed)")]
    detail = list(book["Device detail"].iter_rows(values_only=True))
    assert detail[0][-1] == "distributor"
    assert {r[0]: r[-1] or "" for r in detail[1:]} == named
    assert book.sheetnames[-1] == "By distributor"
    parts = list(book["By distributor"].iter_rows(values_only=True))
    assert [(r[0], r[-1]) for r in parts] == [
        ("distributor", "Total"),
        ("Kenya", 1),
        ("PNG (removed)", 1),
        ("No distributor", 1),
    ]
    assert done["rows"] == 1


def test_power_bi_reads_the_distributors(portal: Portal, db_url: str, run_id: int) -> None:
    with portal.client("billing_manager") as c:
        assert c.post(f"/api/v1/runs/{run_id}/publish").status_code == 200
    named = _as_reporting(
        db_url,
        "SELECT d.device_key, n.name FROM reporting.device_month d "
        "LEFT JOIN reporting.distributor n ON n.id = d.distributor_id ORDER BY d.device_key",
    )
    assert named == [("K1", "Kenya"), ("P1", "PNG"), ("Z9", None)]
    assert _columns(db_url, "device_month")[-2:] == ["category_id", "distributor_id"]
    assert _columns(db_url, "distributor") == ["id", "name"]
