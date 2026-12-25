"""The device grid's lists and filters that open a dashboard number (GET /runs/{id}/devices).

Hand values: tests/fixtures/EXPECTED.md. 169 devices on the invoice, 157 of them counted; 105
matched there = 97 by ID + 8 by vehicle; a vehicle match has 15 rows in all,
7 of them AX-side; 22 unexplained; of the counted devices, 8 have no
product, of all on the invoice 10 (5 blank, 5 not in the listing).
"""

import io

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from tests.api.portal import Portal
from tests.api.test_publish_lock_api import _ran
from tests.api.test_results_api import _n


@pytest.fixture
def run_id(portal: Portal) -> int:
    return _ran(portal)


def _status(c: TestClient, run_id: int, query: str) -> int:
    return c.get(f"/api/v1/runs/{run_id}/devices?{query}").status_code


def test_the_invoice_side_and_its_matched_devices_are_lists(portal: Portal, run_id: int) -> None:
    with portal.client("analyst") as c:
        assert _n(c, run_id, "list=invoiced") == 157
        assert _n(c, run_id, "list=matched") == 105
        assert _n(c, run_id, "list=invoiced&outcome=matched_vehicle") == 8
        assert _n(c, run_id, "outcome=matched_vehicle") == 15


def test_blank_and_named_values_add_up_to_every_device(portal: Portal, run_id: int) -> None:
    with portal.client("analyst") as c:
        assert _n(c, run_id, "list=invoiced&blank=product") == 8
        named = [
            p["product_info"]
            for p in c.get(f"/api/v1/runs/{run_id}/products").json()
            if p["product_info"] is not None
        ]
        by_name = sum(_n(c, run_id, f"product={p}") for p in named)
        assert by_name + _n(c, run_id, "blank=product") == 188
        # Region is written on the invoice, business line on AX, so the other side has none.
        assert _n(c, run_id, "list=invoiced&blank=region") == 0
        assert _n(c, run_id, "blank=region") == 188 - 169
        assert _n(c, run_id, "outcome=ax_only&blank=service") == 12
        assert _n(c, run_id, "outcome=ax_only&blank=business_line") == 0
        both = _n(c, run_id, "blank=product&blank=region")
        assert both == _n(c, run_id, "blank=product") - 10


def test_a_dimension_cannot_be_blank_and_have_a_value(portal: Portal, run_id: int) -> None:
    with portal.client("analyst") as c:
        assert _status(c, run_id, "blank=product&product=SFM") == 422
        assert _status(c, run_id, "blank=product&region=greece") == 200
        assert _status(c, run_id, "blank=outcome") == 422  # never blank


def test_each_cell_of_the_unexplained_table_opens_its_devices(portal: Portal, run_id: int) -> None:
    with portal.client("analyst") as c:
        cells = c.get(f"/api/v1/runs/{run_id}/unexplained").json()
        assert sum(cell["devices"] for cell in cells) == 22
        for cell in cells:
            query = (
                f"outcome=unexplained&unexplained_group={cell['unexplained_group']}"
                f"&unit_status={cell['unit_status']}"
            )
            assert _n(c, run_id, query) == cell["devices"], query
        assert _status(c, run_id, "unexplained_group=other") == 422


def test_a_new_list_downloads_the_rows_the_screen_shows(portal: Portal, run_id: int) -> None:
    body = {"list": "invoiced", "filters": {"blank": ["product"]}}
    with portal.client("analyst") as c:
        url = f"/api/v1/runs/{run_id}/list-exports"
        started = c.post(url, json=body)
        assert started.status_code == 202, started.text
        portal.run_jobs()
        file = c.get(f"/api/v1/exports/{started.json()['export_id']}/download")
        assert file.status_code == 200, file.text
        both = {"list": "invoiced", "filters": {"blank": ["product"], "product": "SFM"}}
        assert c.post(url, json=both).status_code == 422
    assert load_workbook(io.BytesIO(file.content)).worksheets[0].max_row == 8 + 1
