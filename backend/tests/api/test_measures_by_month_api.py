"""Approved measures month by month (ADR 0012, addendum of 2026-12-24).

Hand values: tests/fixtures/EXPECTED.md, "Widgets by month".
"""

import asyncio
from datetime import date
from typing import Any

import pytest

from app.api.deps import get_builder_enabled
from app.dashboards.measures import MEASURES
from app.db import measures
from app.db.kpi_lists import list_devices
from app.db.models import ReconRun
from app.db.results import DeviceFilter, devices
from tests.api.portal import Portal
from tests.api.test_publish_lock_api import _ran
from tests.api.test_team_kpis_api import _september
from tests.api.test_widget_data_api import _clone_run, _data

TODAY = date(2026, 12, 20)


@pytest.fixture
def run_id(portal: Portal) -> int:
    portal.app.dependency_overrides[get_builder_enabled] = lambda: True
    return _ran(portal)


def _ask(portal: Portal, run_id: int, role: str = "analyst", **config: Any) -> dict[str, Any]:
    widget = {"id": "m1", "type": "measure", "version": 1, "config": {"months": 3, **config}}
    with portal.client(role) as c:
        (result,) = _data(c, run_id, widget)
    assert result["status"] == "ok", result
    data: dict[str, Any] = result["data"]
    return data


def _values(data: dict[str, Any]) -> list[tuple[str, float | None, int | None]]:
    return [(m["period"], m["value"], m["count"]) for m in data["months"]]


def _table(data: dict[str, Any]) -> dict[tuple[str, str | None], list[int | None]]:
    return {(r["kind"], r["key"]): r["counts"] for r in data["table"]}


def test_each_month_has_its_hand_count_and_a_month_without_a_run_is_not_zero(
    portal: Portal, run_id: int
) -> None:
    _september(portal, run_id)
    got = _ask(portal, run_id, measure="unexplained")
    assert _values(got) == [("2026-09", 22, 22), ("2026-10", None, None), ("2026-11", 34, 34)]
    assert (got["chart"], got["value"]) == ("bar", 34)
    assert [m["run_id"] is None for m in got["months"]] == [False, True, False]
    assert got["months"][-1]["run_id"] == run_id
    # Match % opens the devices that are not matched.
    percent = _values(_ask(portal, run_id, measure="match_pct"))
    assert percent == [("2026-09", 70.0, 45), ("2026-10", None, None), ("2026-11", 62.13, 64)]
    # September has no earlier month to be new against.
    new = _values(_ask(portal, run_id, measure="new_unexplained"))
    assert new == [("2026-09", None, None), ("2026-10", None, None), ("2026-11", 19, 19)]


def test_months_by_a_second_split_equal_the_hand_counts(portal: Portal, run_id: int) -> None:
    _september(portal, run_id)
    got = _ask(portal, run_id, measure="td_devices", break_down_by="outcome")
    assert got["chart"] == "table"
    assert [m["value"] for m in got["months"]] == [150, None, 169]
    assert got["table"][0]["key"] == "matched_id"  # the largest of the newest month
    assert _table(got) == {
        ("value", "matched_id"): [97, None, 97],
        ("value", "unexplained"): [21, None, 34],
        ("value", "ended_line_still_invoiced"): [13, None, 13],
        ("value", "matched_vehicle"): [8, None, 8],
        ("value", "routes"): [0, None, 6],
        ("value", "standby"): [6, None, 6],
        ("value", "template"): [3, None, 3],
        ("value", "once"): [2, None, 2],
    }
    # Shortened to the newest month's two largest, the rest of each month is in Other.
    short = _ask(portal, run_id, measure="td_devices", break_down_by="outcome", limit=2)
    assert short["rows_not_shown"] == 6
    assert _table(short) == {
        ("value", "matched_id"): [97, None, 97],
        ("value", "unexplained"): [21, None, 34],
        ("other", None): [32, None, 38],
    }


def test_a_value_of_an_older_month_only_has_its_row(portal: Portal, run_id: int) -> None:
    _september(portal, run_id)
    portal.query(
        "UPDATE recon.device_result SET product_info = 'OLD ONE' WHERE device_key = 'GONE-1' "
        "RETURNING id"
    )
    got = _ask(portal, run_id, measure="unexplained", break_down_by="product", limit=50)
    assert _table(got)[("value", "OLD ONE")] == [1, None, 0]


def test_leading_months_without_a_run_are_left_out(portal: Portal, run_id: int) -> None:
    assert _values(_ask(portal, run_id, measure="unexplained", months=24)) == [("2026-11", 34, 34)]


def test_an_unpublished_or_later_run_is_never_a_month(portal: Portal, run_id: int) -> None:
    _clone_run(portal, run_id, date(2026, 10, 1), "succeeded")
    _clone_run(portal, run_id, date(2026, 12, 1), "published")
    _clone_run(portal, run_id, date(2026, 8, 1), "published")  # before the three months
    for role in ("administrator", "analyst"):
        got = _values(_ask(portal, run_id, role, measure="unexplained"))
        assert got == [("2026-11", 34, 34)]


def test_months_are_refused_for_the_numbers_without_them(portal: Portal, run_id: int) -> None:
    config = {"measure": "open_cases", "months": 3}
    with portal.client("analyst") as c:
        (result,) = _data(c, run_id, {"id": "m", "type": "measure", "version": 1, "config": config})
        registry = c.get("/api/v1/dashboard-measures").json()["measures"]
    assert (result["status"], result["reason"]) == ("invalid", "months_not_allowed")
    without = {m["key"] for m in registry if not m["by_month"]}
    assert without == {"customers_gap", "overdue_lines", "active_not_billed", "open_cases"}


def test_every_month_of_every_measure_and_split_equals_the_list_it_opens(
    portal: Portal, run_id: int
) -> None:
    """Generated from the registry, as in test_measures_api.py."""
    _september(portal, run_id)

    async def check() -> int:
        checked = 0
        async with portal.sm() as db:
            now = await db.get(ReconRun, run_id)
            assert now is not None

            async def grid(run: ReconRun, opens: measures.Opens, part: dict[str, Any]) -> int:
                """The rows the Devices screen lists for a link."""
                blank = (*opens["blank"], *part.pop("blank", ()))
                f = DeviceFilter(**{**opens["filters"], **part}, blank=blank)
                if opens["list"] is None:
                    return len(await devices(db, run.id, f, after_id=None, limit=None))
                return len(await list_devices(db, run, opens["list"], f, after_id=None, limit=None))

            for m in MEASURES.values():
                if not m.by_month or m.family == "agreement":  # those have no list
                    continue
                for split in (None, *m.breakdowns):
                    got = await measures.over_months(
                        db, now, m, DeviceFilter(), split, "value_desc", 1000, 3, TODAY
                    )
                    for i, month in enumerate(got["months"]):
                        if month["run_id"] is None or month["value"] is None:
                            continue
                        run = await db.get(ReconRun, month["run_id"])
                        assert run is not None
                        where = (m.key, split, month["period"])
                        assert month["count"] == await grid(run, got["opens"], {}), where
                        for row in got["table"]:
                            part: dict[str, Any] = (
                                {"blank": (split,)}
                                if row["kind"] == "blank"
                                else {str(split): row["key"]}
                            )
                            n = await grid(run, got["opens"], part)
                            assert row["counts"][i] == n, (*where, row["key"])
                            checked += 1
        return checked

    assert asyncio.run(check()) > 500
