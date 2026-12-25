"""Splits and filters by a column of the loaded files (ADR 0014).

Hand values: tests/fixtures/EXPECTED.md, "Splits by a column of the files".
"""

import asyncio
from typing import Any

import pytest

from app.api.deps import get_builder_enabled
from app.dashboards.fields import FIELDS
from app.dashboards.measures import MEASURES
from app.db import measures
from app.db.kpi_lists import list_devices
from app.db.models import ReconRun
from app.db.results import DeviceFilter, devices
from tests.api.portal import Portal
from tests.api.test_growth_api import _ask, _rows
from tests.api.test_measures_api import TODAY
from tests.api.test_publish_lock_api import _ran
from tests.api.test_team_kpis_api import _download, _september
from tests.api.test_team_kpis_api import _rows as _paged
from tests.api.test_widget_data_api import _data


@pytest.fixture
def run_id(portal: Portal) -> int:
    portal.app.dependency_overrides[get_builder_enabled] = lambda: True
    return _ran(portal)


def _parts(portal: Portal, run_id: int, measure: str, split: str, **config: Any) -> dict[Any, int]:
    """Each part's count; None: no value."""
    got = _ask(portal, run_id, measure=measure, break_down_by=split, limit=50, **config)
    return {r["key"]: r["count"] for r in got["rows"]}


CONNECTIONS = {
    "ax.network_provider": {
        "VODAFONE G": 73,
        None: 52,
        "VODAFONE": 11,
        "COSMOTE": 7,
        "NO SIM": 3,
    },
    "ax.billing_frequency": {
        "Τρίμηνη": 83,
        "Ετήσια": 37,
        "Μηνιαίο": 24,
        "Διετία": 1,
        "Εξαμηνιαία": 1,
    },
    "ax.service_end.month": {None: 128, "2026-10": 11, "2026-09": 4, "2026-11": 3},
    "ax.last_invoice_date.quarter": {
        "2026-Q4": 107,
        "2026-Q1": 24,
        "2026-Q3": 8,
        None: 4,
        "2026-Q2": 3,
    },
}
DEVICES = {
    "unit.product_type": {
        "SFM": 93,
        "WITH U MOTO": 30,
        "SAM": 12,
        "WITH U CAR": 10,
        "CIT": 8,
        "SSC": 7,
        "People": 2,
        "DEMO": 1,
        None: 6,
    },
    "unit.created_date.year": {
        "2023": 39,
        "2024": 37,
        "2025": 33,
        "2026": 26,
        "2022": 12,
        "2020": 12,
        "2021": 5,
        None: 5,
    },
    "ax.network_provider": {"VODAFONE G": 64, "VODAFONE": 10, "COSMOTE": 7, None: 88},
    "ax.billing_frequency": {
        "Τρίμηνη": 69,
        "Ετήσια": 32,
        "Μηνιαίο": 14,
        "Εξαμηνιαία": 1,
        None: 54,
    },
    "invoice.service_start.year": {
        "2026": 95,
        "2025": 23,
        "2023": 20,
        "2024": 18,
        "2022": 13,
        None: 1,
    },
}


def test_connections_and_subscriptions_by_a_column_equal_the_hand_counts(
    portal: Portal, run_id: int
) -> None:
    for split, expected in CONNECTIONS.items():
        assert _parts(portal, run_id, "connections", split) == expected, split
    years = _parts(portal, run_id, "subscriptions", "ax.service_start.year")
    assert years == {
        "2024": 67,
        "2026": 63,
        "2025": 45,
        "2023": 27,
        "2022": 18,
        "2021": 5,
        "2020": 4,
        "2019": 3,
        "2017": 1,
    }
    customers = _parts(portal, run_id, "connections", "customer")
    assert [customers[k] for k in ("542655552", "523498197", "797858490")] == [34, 6, 5]


def test_invoiced_devices_by_a_column_equal_the_hand_counts(portal: Portal, run_id: int) -> None:
    for split, expected in DEVICES.items():
        assert _parts(portal, run_id, "td_devices", split) == expected, split
    models = _parts(portal, run_id, "td_devices", "unit.unit_model")
    assert [models[k] for k in ("FMC920", "FMB120", "FMB920", "FMC130", None)] == [
        17,
        15,
        14,
        13,
        50,
    ]
    # One row per device in the unit listing, so the rest is one figure; not so for AX lines.
    few: dict[str, Any] = {"measure": "td_devices", "limit": 2}
    unit = _ask(portal, run_id, break_down_by="unit.product_type", **few)
    assert [(r["kind"], r["count"]) for r in unit["rows"]] == [
        ("value", 93),
        ("value", 30),
        ("blank", 6),
        ("other", 40),
    ]
    assert unit["parts_add_up"] is True
    lines = _ask(portal, run_id, break_down_by="ax.network_provider", **few)
    assert [r["kind"] for r in lines["rows"]] == ["value", "value", "blank"]
    assert lines["parts_add_up"] is False


def test_connections_are_filtered_by_product_customer_or_column(
    portal: Portal, run_id: int
) -> None:
    def value(measure: str = "connections", **config: Any) -> float | None:
        got: float | None = _ask(portal, run_id, measure=measure, **config)["value"]
        return got

    sfm = _parts(portal, run_id, "connections", "ax.network_provider", filters={"product": "SFM"})
    assert sfm == {"VODAFONE G": 47, None: 28, "VODAFONE": 9, "COSMOTE": 3, "NO SIM": 3}
    assert value(filters={"product": "SFM"}) == 90
    assert value(filters={"customer": "542655552"}) == 34
    assert value(filters={"ax.billing_frequency": "Ετήσια"}) == 37
    assert value("subscriptions", blank=["ax.network_provider"]) == 89
    assert value(filters={"product": "SFM"}, blank=["ax.network_provider"]) == 28


def test_every_column_equals_the_list_it_opens(portal: Portal, run_id: int) -> None:
    """Generated from the registry. One measure is enough: the others add clauses to it, which
    test_measures_api covers."""

    async def check() -> int:
        checked = 0
        async with portal.sm() as db:
            run = await db.get(ReconRun, run_id)
            assert run is not None
            for split in FIELDS:
                got = await measures.data(
                    db, run, MEASURES["devices"], DeviceFilter(), split, "label", 1000, TODAY
                )
                assert got["value"] == 188
                parts = 0
                for row in got["rows"]:
                    blank = row["kind"] == "blank"
                    f = DeviceFilter.of(
                        {} if blank else {split: row["key"]}, [split] if blank else []
                    )
                    listed = await devices(db, run.id, f, after_id=None, limit=None)
                    assert row["count"] == len(listed) > 0, (split, row["key"])
                    parts += row["count"]
                    checked += 1
                assert parts == 188 if got["parts_add_up"] else parts >= 188, split
        return checked

    assert asyncio.run(check()) > 300


def test_each_month_is_read_from_its_own_files(portal: Portal, run_id: int) -> None:
    _september(portal, run_id)
    ((sept,),) = portal.query("SELECT id FROM recon.recon_run WHERE period = '2026-09-01'")
    portal.query(
        "WITH b AS (INSERT INTO staging.import_batch (source_type, period, original_filename, "
        " sha256, size_bytes, status) VALUES ('ax', '2026-09-01', 'x', 'x', 1, 'ready') "
        " RETURNING id), "
        "l AS (INSERT INTO staging.ax_agreement_line (batch_id, source_row, ax_entity, device_key, "
        " network_provider) SELECT b.id, source_row, ax_entity, device_key, 'OLD NETWORK' "
        " FROM staging.ax_agreement_line, b WHERE network_provider = 'COSMOTE' RETURNING 1) "
        "UPDATE recon.recon_run SET ax_batch_ids = ARRAY[b.id] FROM b WHERE recon_run.id = :r "
        "RETURNING 1",
        r=sept,
    )
    got = _ask(portal, run_id, measure="td_devices", break_down_by="ax.network_provider", months=3)
    rows = _rows(got)
    assert rows["COSMOTE"][0] == [0, None, 7]
    assert rows["OLD NETWORK"][0][1:] == [None, 0]
    assert rows["OLD NETWORK"][0][0] > 0

    async def listed(run: int, value: str) -> int:
        async with portal.sm() as db:
            at = await db.get(ReconRun, run)
            assert at is not None
            f = DeviceFilter.of({"ax.network_provider": value})
            return len(await list_devices(db, at, "invoiced", f, after_id=None, limit=None))

    assert asyncio.run(listed(sept, "OLD NETWORK")) == rows["OLD NETWORK"][0][0]


def test_a_newer_file_of_the_month_replaces_the_value(portal: Portal, run_id: int) -> None:
    ((key, agreement, line_no),) = portal.query(
        "SELECT device_key, agreement, line_no FROM staging.ax_agreement_line "
        "WHERE network_provider = 'COSMOTE' AND device_key IN "
        "(SELECT device_key FROM recon.device_result WHERE run_id = :r AND on_invoice) AND "
        "device_key IN (SELECT device_key FROM staging.ax_agreement_line GROUP BY 1 "
        "HAVING count(*) = 1) LIMIT 1",
        r=run_id,
    )
    portal.query(
        "WITH b AS (INSERT INTO staging.import_batch (source_type, period, original_filename, "
        " sha256, size_bytes, status) VALUES ('ax', '2026-11-01', 'x', 'x', 1, 'ready') "
        " RETURNING id), "
        "l AS (INSERT INTO staging.ax_agreement_line (batch_id, source_row, ax_entity, device_key, "
        " agreement, line_no, network_provider) SELECT id, 1, '41', :k, :a, :n, 'NOVA' FROM b "
        " RETURNING 1), "
        "u AS (INSERT INTO staging.import_batch (source_type, period, original_filename, sha256, "
        " size_bytes, status, snapshot_at) VALUES ('unit_listing', '2026-11-01', 'x', 'y', 1, "
        " 'ready', '2027-01-01') RETURNING id), "
        "v AS (INSERT INTO staging.unit_snapshot_row (batch_id, source_row, snapshot_at, "
        " device_key, make) SELECT id, n, '2027-01-01', :k, 'MAKE ' || n FROM u, "
        " generate_series(1, 2) n RETURNING 1) "
        "UPDATE recon.recon_run SET ax_batch_ids = ax_batch_ids || b.id, "
        " unit_batch_ids = unit_batch_ids || u.id FROM b, u WHERE recon_run.id = :r RETURNING 1",
        k=key,
        a=agreement,
        n=line_no,
        r=run_id,
    )
    networks = _parts(portal, run_id, "td_devices", "ax.network_provider")
    assert networks["NOVA"] == 1
    assert networks["COSMOTE"] == 6  # 7 before its only line was updated
    makes = _parts(portal, run_id, "td_devices", "unit.make")
    assert makes["MAKE 1"] == 1  # the first row of the newest listing, as the engine reads it
    assert "MAKE 2" not in makes


def test_a_newer_invoice_file_replaces_the_same_lines(portal: Portal, run_id: int) -> None:
    split = "invoice.service_start.year"
    before = _parts(portal, run_id, "td_devices", split)
    ((key,),) = portal.query(
        "SELECT min(device_key) FROM staging.td_invoice_line "
        "WHERE date_part('year', start_utc) = 2022"
    )
    portal.query(
        "WITH b AS (INSERT INTO staging.import_batch (source_type, period, original_filename, "
        " sha256, size_bytes, status) VALUES ('invoice_3dt', '2026-11-01', 'x', 'z', 1, 'ready') "
        " RETURNING id), "
        "l AS (INSERT INTO staging.td_invoice_line (batch_id, source_row, period, invoice, "
        " device_key, service_name, start_utc) SELECT b.id, source_row, period, invoice || ' ', "
        " device_key, lower(service_name), '2019-05-01' FROM staging.td_invoice_line, b "
        " WHERE device_key = :k RETURNING 1) "
        "UPDATE recon.recon_run SET td_batch_ids = td_batch_ids || b.id FROM b "
        "WHERE recon_run.id = :r RETURNING 1",
        k=key,
        r=run_id,
    )
    after = _parts(portal, run_id, "td_devices", split)
    assert after["2019"] == 1
    assert after["2022"] == before["2022"] - 1 == 12


def test_the_devices_screen_and_its_excel_take_the_same_filters(
    portal: Portal, run_id: int
) -> None:
    path = f"/api/v1/runs/{run_id}/devices"
    with portal.client("analyst") as c:
        by_value = _paged(c, path, list="invoiced", field="ax.network_provider=VODAFONE G")
        both = {"field": ["ax.network_provider=VODAFONE G", "unit.product_type=SFM"]}
        by_two = _paged(c, path, list="invoiced", **both)
        none = _paged(c, path, list="invoiced", blank="ax.network_provider")
        assert (len(by_value), len(none)) == (64, 88)
        assert 0 < len(by_two) < 64
        for bad in (
            {"field": "ax.job_number=1"},  # it names a connection
            {"field": "ax.network_provider"},  # no value
            {"blank": "ax.job_number"},
            {"field": "ax.network_provider=COSMOTE", "blank": "ax.network_provider"},
        ):
            assert c.get(path, params=bad).status_code == 422, bad
        fields = {"ax.network_provider": "VODAFONE G"}
        sheet = _download(portal, c, run_id, list="invoiced", filters={"fields": fields})
        assert len(sheet) == 64 + 1
        bad_body = {"list": "invoiced", "filters": {"fields": {"ax.job_number": "1"}}}
        assert c.post(f"/api/v1/runs/{run_id}/list-exports", json=bad_body).status_code == 422


def test_values_are_looked_up_where_the_measure_counts(portal: Portal, run_id: int) -> None:
    path = f"/api/v1/runs/{run_id}/filter-values"

    def ask(**body: Any) -> dict[str, Any]:
        with portal.client("analyst") as c:
            response = c.post(path, json=body)
        assert response.status_code == 200, response.text
        got: dict[str, Any] = response.json()
        return got

    devices_ = ask(dimension="ax.network_provider", search="voda")
    assert [v["key"] for v in devices_["values"]] == ["VODAFONE G", "VODAFONE"]
    lines = ask(dimension="ax.network_provider", measure="subscriptions")
    assert {v["key"]: v["devices"] for v in lines["values"]} == {
        "VODAFONE G": 110,
        "VODAFONE": 17,
        "COSMOTE": 14,
        "NO SIM": 3,
    }
    assert lines["blank"] == 89
    customers = ask(dimension="customer", measure="connections")
    assert (customers["values"][0]["key"], customers["values"][0]["devices"]) == ("542655552", 34)
    with portal.client("analyst") as c:
        assert c.post(path, json={"dimension": "ax.job_number"}).status_code == 422


def test_a_column_that_names_someone_is_refused_in_a_widget(portal: Portal, run_id: int) -> None:
    for config in (
        {"measure": "devices", "break_down_by": "ax.job_number"},
        {"measure": "devices", "filters": {"ax.manager": "x"}},
        {"measure": "connections", "break_down_by": "unit.make"},  # not in the agreements file
        {"measure": "customers_gap", "break_down_by": "unit.make"},
    ):
        widget = {"id": "m", "type": "measure", "version": 1, "config": config}
        with portal.client("analyst") as c:
            (result,) = _data(c, run_id, widget)
        assert result["status"] == "invalid", config
