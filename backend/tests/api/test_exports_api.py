"""Exports (Phase 4 spec): an export job writes the file; it is fetched by id.

csv headers are written out here by hand from the spec of each view (README, Exports).
"""

import csv
import io

from fastapi.testclient import TestClient
from httpx import Response

from tests.api.portal import Portal
from tests.api.test_publish_lock_api import _ran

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
]
CUSTOMER_HEADER = [
    "customer_key",
    "customer_from_ax",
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
]
FINDING_HEADER = ["device_key", "finding", "company", "unit_name", "product_type"]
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
    assert len(unexplained) - 1 == 34
    assert {row[1] for row in unexplained[1:]} == {"unexplained"}
    assert customers[0] == CUSTOMER_HEADER
    assert len(customers) - 1 == 108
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
