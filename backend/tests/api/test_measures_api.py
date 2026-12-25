"""Approved measures (ADR 0012): each number and each part equals the rows the grid lists.

Hand values: tests/fixtures/EXPECTED.md (Phases 2 and 4, Team KPIs, Connections).
"""

import asyncio
from datetime import date
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.dashboards.fields import FIELDS
from app.dashboards.measures import DIMENSIONS, MEASURES
from app.db import measures
from app.db.kpi_lists import list_devices
from app.db.models import ReconRun
from app.db.results import DeviceFilter, devices
from tests.api.portal import Portal
from tests.api.test_publish_lock_api import _ran
from tests.api.test_team_kpis_api import _september

TODAY = date(2026, 12, 20)
DEVICE_MEASURES = [m for m in MEASURES.values() if m.family == "device"]


@pytest.fixture
def run_id(portal: Portal) -> int:
    return _ran(portal)


def test_every_allowed_measure_and_split_equals_the_grid(portal: Portal, run_id: int) -> None:
    """Generated from the registry, so a new measure is covered as soon as it is added."""
    _september(portal, run_id)

    async def grid(db: AsyncSession, run: ReconRun, opens: dict[str, Any]) -> int:
        """The rows the Devices screen lists for a link, as its endpoint reads them."""
        f = DeviceFilter(**opens["filters"], blank=opens["blank"])
        if opens["list"] is None:
            return len(await devices(db, run.id, f, after_id=None, limit=None))
        return len(await list_devices(db, run, opens["list"], f, after_id=None, limit=None))

    async def check() -> int:
        checked = 0
        async with portal.sm() as db:
            run = await db.get(ReconRun, run_id)
            assert run is not None
            for m in DEVICE_MEASURES:
                for split in (None, *m.breakdowns):
                    got = await measures.data(
                        db, run, m, DeviceFilter(), split, "value_desc", 1000, TODAY
                    )
                    where = (m.key, split)
                    assert got["value"] == await grid(db, run, dict(got["opens"])), where
                    if split is None:
                        continue
                    parts = 0
                    for row in got["rows"]:
                        opens = dict(got["opens"])
                        if row["kind"] == "blank":
                            opens["blank"] = (*got["opens"]["blank"], split)
                        else:
                            opens["filters"] = {**got["opens"]["filters"], split: row["key"]}
                        assert row["count"] == await grid(db, run, opens), (*where, row["key"])
                        assert row["count"] > 0
                        parts += row["count"]
                        checked += 1
                    if got["parts_add_up"]:
                        assert parts == got["value"], where
                    else:
                        assert parts >= got["value"], where
        return checked

    assert asyncio.run(check()) > 300


def test_hand_counted_totals_and_parts(portal: Portal, run_id: int) -> None:
    async def read(key: str, split: str | None = None, **f: Any) -> measures.Data:
        async with portal.sm() as db:
            run = await db.get(ReconRun, run_id)
            assert run is not None
            return await measures.data(
                db, run, MEASURES[key], DeviceFilter(**f), split, "value_desc", 3, TODAY
            )

    def get(key: str, split: str | None = None, **f: Any) -> measures.Data:
        return asyncio.run(read(key, split, **f))

    values = {"devices": 188, "td_devices": 157, "matched": 105, "unexplained": 22, "ax_only": 12}
    assert {k: get(k)["value"] for k in values} == values
    assert get("match_pct")["value"] == 66.88
    assert get("match_pct")["opens"]["count"] == 52  # the devices that are not matched
    assert get("customers_gap")["value"] == 19
    assert get("unexplained", unit_status="Active")["value"] == 19
    by_outcome = {r["key"]: r["count"] for r in get("matched", "outcome")["rows"]}
    assert by_outcome == {"matched_id": 97, "matched_vehicle": 8}

    # 157 counted on the invoice: SFM 86, SAM 12, CIT 8 are not the three largest, so read them all.
    split = get("td_devices", "product")
    assert split["value"] == 157
    assert split["rows"][0] == {"key": "SFM", "label": "SFM", "kind": "value", "count": 86}
    assert [r["kind"] for r in split["rows"]] == ["value", "value", "value", "blank", "other"]
    assert split["rows"][3]["count"] == 8
    assert sum(r["count"] for r in split["rows"]) == 157
    assert split["rows_not_shown"] > 0

    # A device can have several services: no "Other", and the total is not the sum of the bars.
    services = get("td_devices", "service")
    assert services["value"] == 157
    assert services["parts_add_up"] is False
    assert "other" not in {r["kind"] for r in services["rows"]}


def test_a_missing_earlier_month_is_not_zero(portal: Portal, run_id: int) -> None:
    async def read(key: str) -> measures.Data:
        async with portal.sm() as db:
            run = await db.get(ReconRun, run_id)
            assert run is not None
            return await measures.data(
                db, run, MEASURES[key], DeviceFilter(), None, "value_desc", 10, TODAY
            )

    new, plain, cases = (asyncio.run(read(k)) for k in ("new_unexplained", "devices", "open_cases"))
    assert (new["value"], new["previous"]) == (None, None)
    assert (plain["value"], plain["previous"]) == (188, None)
    assert plain["previous_reason"] == "no_earlier_month"
    assert (cases["previous"], cases["previous_reason"]) == (None, "as_of_today")


def test_equal_counts_keep_their_order_and_sorts_are_as_asked(portal: Portal, run_id: int) -> None:
    async def read(sort: str) -> list[tuple[str | None, int]]:
        async with portal.sm() as db:
            run = await db.get(ReconRun, run_id)
            assert run is not None
            m = MEASURES["devices"]
            got = await measures.data(db, run, m, DeviceFilter(), "company", sort, 1000, TODAY)
            return [(r["label"], r["count"]) for r in got["rows"] if r["kind"] == "value"]

    down, up, label = (asyncio.run(read(s)) for s in ("value_desc", "value_asc", "label"))
    assert asyncio.run(read("label_desc")) == label[::-1]
    assert down == sorted(down, key=lambda r: (-r[1], r[0] or ""))
    assert up == sorted(up, key=lambda r: (r[1], r[0] or ""))
    assert label == sorted(label, key=lambda r: r[0] or "")


def test_the_registry_is_published(portal: Portal) -> None:
    with portal.client("viewer") as c:
        body = c.get("/api/v1/dashboard-measures").json()
    got = {m["key"]: m for m in body["measures"]}
    assert set(got) == set(MEASURES)
    assert got["unexplained"]["fixed_outcome"] == "unexplained"
    assert got["open_cases"]["as_of"] == "today"
    dims = {d["key"]: d for d in body["dimensions"]}
    assert list(dims) == [*DIMENSIONS, *FIELDS]
    assert dims["ax.network_provider"] == {
        "key": "ax.network_provider",
        "several": True,
        "can_be_blank": True,
        "values": None,
    }
    assert "ax.network_provider" in got["connections"]["breakdowns"]
    assert "unit.make" not in got["connections"]["filters"]  # not in the agreements file
    assert "unit.make" in got["match_pct"]["filters"]
    assert got["customers_gap"]["filters"] == []
    assert dims["service"]["several"] is True
    assert dims["region"]["values"] == ["greece", "international"]
    assert dims["product"]["values"] is None


def test_a_customer_is_named_from_any_of_its_devices(portal: Portal, run_id: int) -> None:
    # An unexplained device has no AX line of its own: its customer's name is on the others.
    changed = portal.query(
        "UPDATE recon.device_result SET ax_billing_customer_name = 'Ήλιος Μεταφορές' "
        "WHERE run_id = :r AND customer_key = '542655552' "
        "AND ax_billing_customer_name IS NOT NULL RETURNING outcome",
        r=run_id,
    )
    assert changed

    async def read() -> measures.Data:
        async with portal.sm() as db:
            run = await db.get(ReconRun, run_id)
            assert run is not None
            return await measures.data(
                db, run, MEASURES["unexplained"], DeviceFilter(), "customer", "label", 50, TODAY
            )

    labels = {r["key"]: r["label"] for r in asyncio.run(read())["rows"]}
    assert labels["542655552"] == "Ήλιος Μεταφορές"
    assert labels["XKIAOOHMK"] == "XKIAOOHMK"  # not in AX: its 3DT company is its name
