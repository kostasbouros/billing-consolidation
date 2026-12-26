"""Exports (Phase 4 spec): an export job writes the file; it is fetched by id.

csv headers are written out here by hand from the spec of each view (README, Exports).
"""

import csv
import io
import json
from pathlib import Path

from fastapi.testclient import TestClient
from httpx2 import Response
from openpyxl import Workbook, load_workbook

from tests.api.portal import Portal
from tests.api.test_publish_lock_api import _ran

OUTCOME_NAMES = [
    "matched_id",
    "matched_vehicle",
    "routes",
    "template",
    "standby",
    "once",
    "ended_line_still_invoiced",
    "unexplained",
    "ax_only",
    "own_category",  # the last one, so that the earlier columns stay in place
]
DEVICE_HEADER = [
    "device_key",
    "outcome",
    "on_invoice",
    "on_ax",
    "customer_key",
    "customer_from_ax",
    "td_region",
    "td_company",
    "td_unit_name",
    "td_services",
    "td_invoice_no",
    "ax_billing_customer_code",
    "ax_billing_customer_name",
    "ax_vehicle",
    "ax_entities",
    "ax_products",
    "review_reason",
    "probable_swap",
    "unexplained_group",
    "unit_status",
    "last_data_days",
    "product_info",
    "unit_model",
    "sim",
    "created_date",
    "marked_product",
    "marked_status",
    "category_name",
    "distributor_name",
]
CUSTOMER_HEADER = [
    "customer_key",
    "customer_from_ax",
    "customer_name",
    "td_devices",
    "ax_devices",
    "matched_id",
    "matched_vehicle",
    "routes",
    "template",
    "standby",
    "once",
    "ended_line_still_invoiced",
    "unexplained",
    "ax_only",
    "gap",
    "flag",
    "own_category",
    "distributor_names",
]
FINDING_HEADER = [
    "device_key",
    "finding",
    "company",
    "unit_name",
    "product_type",
    "category_name",
    "distributor_name",
]
OVERDUE_HEADER = ["ax_line_id", "ax_entity", "agreement", "line_no", "kind", "due"]


def _export(c: TestClient, run_id: int, **body: str) -> Response:
    response: Response = c.post(f"/api/v1/runs/{run_id}/exports", json=body)
    return response


def _csv(portal: Portal, c: TestClient, run_id: int, view: str, region: str) -> list[list[str]]:
    started = _export(c, run_id, format="csv", view=view, region=region)
    assert started.status_code == 202, started.text
    export_id = started.json()["export_id"]
    portal.run_jobs()
    status = c.get(f"/api/v1/exports/{export_id}").json()
    assert status["status"] == "succeeded", status
    file = c.get(f"/api/v1/exports/{export_id}/download")
    assert file.status_code == 200
    assert file.content.startswith(b"\xef\xbb\xbf")  # UTF-8 with BOM, for Excel
    assert f"{view}_2026-11_{region}.csv" in file.headers["content-disposition"]
    return list(csv.reader(io.StringIO(file.content.decode("utf-8-sig"))))


def test_csv_views_have_their_headers_and_rows(portal: Portal) -> None:
    run_id = _ran(portal)
    with portal.client("analyst") as c:
        devices = _csv(portal, c, run_id, "devices", "all")
        international = _csv(portal, c, run_id, "devices", "international")
        unexplained = _csv(portal, c, run_id, "unexplained", "greece")
        customers = _csv(portal, c, run_id, "customers", "all")
        findings = _csv(portal, c, run_id, "active-findings", "all")
        overdue = _csv(portal, c, run_id, "overdue", "all")
    assert devices[0] == DEVICE_HEADER
    assert len(devices) - 1 == 188
    # Every 3DT device is on the Greek invoice; the 19 AX-side devices not invoiced stay.
    assert len(international) - 1 == 19
    assert unexplained[0] == DEVICE_HEADER
    assert len(unexplained) - 1 == 22
    assert {row[1] for row in unexplained[1:]} == {"unexplained"}
    assert customers[0] == CUSTOMER_HEADER
    assert len(customers) - 1 == 100
    # Πελάτης Τιμολόγησης of billing code 542655552 in tests/fixtures/ax.xlsx (raw cells).
    named = {(r[0], r[1]): r[2] for r in customers[1:]}
    assert named[("542655552", "true")] == (
        "TTOTHON ΒΑΨΒΧΝΜΖΓ & ΙΡΖΤΧΦΥΟΖΗΠ ΒΦΥΥΗΑΟΖΘΡΜΠ ΤΕΜΥΘΗΟΦΛΦΧ ΗΖ"
    )
    assert all(name == key for (key, ax), name in named.items() if ax == "false")
    assert findings[0] == FINDING_HEADER
    assert len(findings) - 1 == 9
    assert overdue == [OVERDUE_HEADER]


def test_who_may_export_and_fetch(portal: Portal) -> None:
    run_id = _ran(portal)
    with portal.client("analyst") as c:
        export_id = _export(c, run_id, format="csv", view="devices").json()["export_id"]
        assert _export(c, run_id, format="csv", view="nonsense").status_code == 422
        assert _export(c, run_id, format="pdf", view="devices").status_code == 422
        assert _export(c, 999_999, format="csv", view="devices").status_code == 404
    portal.run_jobs()
    with portal.client("viewer") as c:
        assert _export(c, run_id, format="csv", view="devices").status_code == 403
        assert c.get(f"/api/v1/exports/{export_id}").status_code == 404  # run not published
        assert c.get(f"/api/v1/exports/{export_id}/download").status_code == 404
    with portal.client("billing_manager") as c:
        assert c.post(f"/api/v1/runs/{run_id}/publish").status_code == 200
    with portal.client("viewer") as c:
        assert c.get(f"/api/v1/exports/{export_id}/download").status_code == 200
        ((job_id,),) = portal.query("SELECT id FROM core.job WHERE kind = 'import_batch' LIMIT 1")
        assert c.get(f"/api/v1/exports/{job_id}").status_code == 404  # not an export


def test_an_export_needs_a_run_with_results(portal: Portal) -> None:
    run_id = _ran(portal)
    portal.query("UPDATE recon.recon_run SET status = 'failed' RETURNING id")
    with portal.client("analyst") as c:
        assert _export(c, run_id, format="csv", view="devices").status_code == 409


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _xlsx(portal: Portal, c: TestClient, run_id: int, **body: str) -> tuple[Workbook, Response]:
    started = _export(c, run_id, format="xlsx", **body)
    assert started.status_code == 202, started.text
    portal.run_jobs()
    file = c.get(f"/api/v1/exports/{started.json()['export_id']}/download")
    assert file.status_code == 200
    return load_workbook(io.BytesIO(file.content)), file


def test_xlsx_has_todays_sheets_and_headers_filled_from_the_run(portal: Portal) -> None:
    run_id = _ran(portal)
    expected = json.loads((FIXTURES / "workbook_headers.json").read_text(encoding="utf-8"))
    with portal.client("analyst") as c:
        book, file = _xlsx(portal, c, run_id)  # region defaults to greece
        international, _ = _xlsx(portal, c, run_id, region="international")
        invalid = _export(c, run_id, format="xlsx", view="devices", region="mars")
    assert "Reconciliation_2026-11_Greece.xlsx" in file.headers["content-disposition"]
    assert book.sheetnames == [s["name"] for s in expected["sheets"]]
    for sheet in expected["sheets"]:
        header = [c.value for c in book[sheet["name"]][1]]
        if sheet["name"] == "By region":  # the owner's choice: the engine's outcome names
            assert (header[0], header[-1]) == ("region", "Total")
            assert header[1:-1] == OUTCOME_NAMES
        else:
            assert header == sheet["header"], sheet["name"]

    # Fixture run, by hand (EXPECTED.md): 169 3DT devices, all Greek, 12 of them in no figure,
    # and 19 AX-side devices.
    assert book["Device detail"].max_row - 1 == 188
    assert book["By customer"].max_row - 1 == 100
    summary = {r[0].value: r[1].value for r in book["Summary"].iter_rows(min_row=2)}
    assert (summary["Period"], summary["Scope"], summary["3DT invoiced devices"]) == (
        "2026-11",
        "greece",
        157,
    )
    assert summary["unexplained (3DT devices)"] == 22
    total = [c.value for c in book["By region"][book["By region"].max_row]]
    assert total[0] == "Total" and total[-1] == 188 - 12
    assert international["Device detail"].max_row - 1 == 19  # only the devices on no invoice
    assert invalid.status_code == 422


def test_xlsx_ignores_the_view_and_needs_none(portal: Portal) -> None:
    run_id = _ran(portal)
    with portal.client("analyst") as c:
        assert _export(c, run_id, format="xlsx").status_code == 202
        assert _export(c, run_id, format="csv").status_code == 422  # a csv needs its view
