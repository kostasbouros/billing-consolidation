"""Matching columns by hand (ADR 0010), through the API and the import job.

Files are the anonymised fixtures with renamed headings, or small synthetic ones."""

from datetime import date
from pathlib import Path
from typing import Any

import pytest
from openpyxl import load_workbook

from tests.api.portal import Portal
from tests.api.test_publish_lock_api import _ran
from tests.api.test_removal_api import _snapshot
from tests.api.test_upload_api import FIXTURES, _open
from tests.unit.imports.test_units import unit_row
from tests.unit.imports.xlsx import UNIT_HEADER, UNIT_PREAMBLE, write_xlsx

RENAMES = {
    "unit_listing.xlsx": {"Identifier": "Device", "Company": "Client", "Unit SIM": "SIM card"},
    "invoice_3dt.xlsx": {"IMEI": "Device ID", "Company": "Client"},
    "ax.xlsx": {"SERIAL": "Serial number", "Πελάτης Τιμολόγησης": "Πελάτης"},
}


def _renamed(tmp_path: Path, name: str, *, header_row: int, names: dict[str, str]) -> Path:
    wb = load_workbook(FIXTURES / name)
    for ws in wb:
        for cell in ws[header_row]:
            if isinstance(cell.value, str):
                cell.value = names.get(cell.value.strip(), cell.value)
    path = tmp_path / f"renamed_{name}"
    wb.save(path)
    return path


def _units(tmp_path: Path, name: str = "units.xlsx", **kw: Any) -> Path:
    header = kw.get("header") or [
        {"Identifier": "Device", "Company": "Client"}.get(h, h) for h in UNIT_HEADER
    ]
    rows = kw.get("rows") or [unit_row("A1", tags=name), unit_row("B2", company="Beta")]
    return write_xlsx(tmp_path / name, {"S": [*kw.get("title", UNIT_PREAMBLE), header, *rows]})


def _upload(portal: Portal, path: Path, role: str = "analyst", **data: str) -> int:
    with portal.client(role) as c, path.open("rb") as f:
        sent = c.post(
            "/api/v1/imports", data={"period": "2026-11", **data}, files=[("files", (path.name, f))]
        )
    assert sent.status_code == 202, sent.text
    portal.run_jobs()
    return int(sent.json()["batches"][0]["batch_id"])


def _get(portal: Portal, url: str, expect: int = 200, role: str = "analyst") -> Any:
    with portal.client(role) as c:
        got = c.get(f"/api/v1/imports/{url}")
    assert got.status_code == expect, got.text
    return got.json()


def _post(
    portal: Portal, batch_id: int, body: dict[str, Any], expect: int = 202, role: str = "analyst"
) -> Any:
    with portal.client(role) as c:
        got = c.post(f"/api/v1/imports/{batch_id}/columns", json=body)
    assert got.status_code == expect, got.text
    portal.run_jobs()
    return got.json()


def _chosen(page: dict[str, Any], source: str | None = None) -> dict[str, Any]:
    """What the page would send if the person agreed with every suggestion."""
    source = source or page["source_type"]
    (fields,) = [s["fields"] for s in page["sources"] if s["source_type"] == source]
    return {
        "source_type": source,
        "header_row": page["header_row"],
        "columns": {f["field"]: f["heading"] for f in fields if f["heading"]},
    }


def test_unknown_headings_wait_for_a_person_who_matches_them(
    portal: Portal, tmp_path: Path
) -> None:
    _open(portal)
    batch_id = _upload(portal, _units(tmp_path))
    batch = _get(portal, str(batch_id))
    assert (batch["status"], batch["column_match"], batch["row_count"]) == (
        "needs_mapping", None, None,
    )  # fmt: skip
    (issue,) = _get(portal, f"{batch_id}/issues")["items"]
    assert issue["code"] == "unknown_source" and "match its columns" in issue["message"]

    page = _get(portal, f"{batch_id}/columns")
    assert (page["source_type"], page["header_row"]) == ("unit_listing", 4)
    assert (page["needs_report_date"], page["needs_ax_entity"]) == (False, False)
    by = {h["name"]: h for h in page["headings"]}
    assert (by["Device"]["filled"], by["Device"]["examples"]) == (2, ["A1", "B2"])
    (fields,) = [s["fields"] for s in page["sources"] if s["source_type"] == "unit_listing"]
    got = {f["field"]: (f["heading"], f["sure"], f["required"]) for f in fields}
    assert got["identifier"] == ("Device", "check", True)
    assert got["company"] == ("Client", "check", True)
    assert got["unit_name"] == ("Unit Name", "same", True)
    assert got["tags"] == ("Tags", "same", False)

    _post(portal, batch_id, _chosen(page))
    batch = _get(portal, str(batch_id))
    assert (batch["status"], batch["row_count"], batch["source_type"]) == (
        "needs_review", 2, "unit_listing",
    )  # fmt: skip
    assert batch["column_match"]["how"] == "person"
    assert batch["column_match"]["by"] == "analyst"
    assert _get(portal, f"{batch_id}/issues")["items"] == []
    assert portal.query(
        "SELECT identifier, company FROM staging.unit_snapshot_row ORDER BY source_row"
    ) == [("A1", "Acme"), ("B2", "Beta")]


def test_a_later_file_with_those_headings_loads_by_itself(portal: Portal, tmp_path: Path) -> None:
    _open(portal)
    first = _upload(portal, _units(tmp_path))
    _post(portal, first, _chosen(_get(portal, f"{first}/columns")))
    later = _upload(portal, _units(tmp_path, "later.xlsx"), role="billing_manager")
    batch = _get(portal, str(later))
    assert (batch["status"], batch["column_match"]["how"]) == ("needs_review", "saved")
    assert batch["column_match"]["by"] == "analyst"  # whose match it was
    assert batch["column_match"]["at"]


def test_changing_the_columns_before_confirming_corrects_the_file_and_the_saved_match(
    portal: Portal, tmp_path: Path
) -> None:
    _open(portal)
    batch_id = _upload(portal, _units(tmp_path))
    right = _chosen(_get(portal, f"{batch_id}/columns"))
    swapped = {**right["columns"], "company": "Unit Name", "unit_name": "Client"}
    _post(portal, batch_id, {**right, "columns": swapped})
    companies = "SELECT company FROM staging.unit_snapshot_row WHERE batch_id = :b ORDER BY 1"
    assert portal.query(companies, b=batch_id) == [(None,), (None,)]

    page = _get(portal, f"{batch_id}/columns")
    assert _chosen(page)["columns"] == swapped  # opens with what was chosen last
    _post(portal, batch_id, right, role="billing_manager")
    assert portal.query(companies, b=batch_id) == [("Acme",), ("Beta",)]  # replaced, not added
    assert portal.query("SELECT columns ->> 'company' FROM core.import_match") == [("Client",)]
    later = _upload(portal, _units(tmp_path, "later.xlsx"))
    assert portal.query(companies, b=later) == [("Acme",), ("Beta",)]


def test_correcting_a_file_read_with_a_saved_match_updates_that_match(
    portal: Portal, tmp_path: Path
) -> None:
    _open(portal)
    first = _upload(portal, _units(tmp_path))
    right = _chosen(_get(portal, f"{first}/columns"))
    wrong = {**right["columns"], "company": "Unit Name", "unit_name": "Client"}
    _post(portal, first, {**right, "columns": wrong})
    # One more column: other headings, so another key, but the saved match still reads it.
    header = [{"Identifier": "Device", "Company": "Client"}.get(h, h) for h in UNIT_HEADER]
    wider = _units(tmp_path, "wider.xlsx", header=[*header, "Extra"])
    later = _upload(portal, wider)
    assert _get(portal, str(later))["column_match"]["how"] == "saved"
    _post(portal, later, right)
    assert portal.query("SELECT columns ->> 'company' FROM core.import_match") == [("Client",)]


def test_a_known_file_can_be_matched_again_too(portal: Portal, tmp_path: Path) -> None:
    _open(portal)
    batch_id = _upload(portal, FIXTURES / "unit_listing.xlsx")
    assert _get(portal, str(batch_id))["column_match"] is None
    page = _get(portal, f"{batch_id}/columns")
    body = _chosen(page)
    del body["columns"]["tags"]
    _post(portal, batch_id, body)
    batch = _get(portal, str(batch_id))
    assert batch["status"] == "needs_review"
    issues = [
        i for i in _get(portal, f"{batch_id}/issues")["items"] if i["code"] == "column_missing"
    ]
    assert [i["column"] for i in issues] == ["Tags"]


def test_a_confirmed_file_or_a_locked_month_refuses(portal: Portal, tmp_path: Path) -> None:
    _open(portal)
    batch_id = _upload(portal, _units(tmp_path))
    body = _chosen(_get(portal, f"{batch_id}/columns"))
    portal.query("UPDATE core.period SET status = 'locked' RETURNING id")
    assert "locked" in _get(portal, f"{batch_id}/columns", 409)["title"]
    assert "locked" in _post(portal, batch_id, body, 409)["title"]
    portal.query("UPDATE core.period SET status = 'open' RETURNING id")
    _post(portal, batch_id, body)
    with portal.client("billing_manager") as c:
        assert c.post(f"/api/v1/imports/{batch_id}/confirm").status_code == 200
    _get(portal, f"{batch_id}/columns", 409)
    _post(portal, batch_id, body, 409)


@pytest.mark.parametrize(
    ("change", "says"),
    [
        ({"identifier": None}, "Identifier"),
        ({"identifier": "Client"}, "Client"),
        ({"identifier": "Nowhere"}, "Nowhere"),
        ({"tags": "Cost"}, "Cost"),
    ],
)
def test_a_match_that_cannot_work_is_refused(
    portal: Portal, tmp_path: Path, change: dict[str, str | None], says: str
) -> None:
    _open(portal)
    header = [{"Identifier": "Device", "Company": "Client"}.get(h, h) for h in UNIT_HEADER]
    batch_id = _upload(portal, _units(tmp_path, header=[*header, "Cost"]))
    page = _get(portal, f"{batch_id}/columns")
    assert "Cost" not in {h["name"] for h in page["headings"]}
    body = _chosen(page)
    body["columns"] = {k: v for k, v in {**body["columns"], **change}.items() if v}
    assert says in _post(portal, batch_id, body, 422)["title"]
    assert _get(portal, str(batch_id))["status"] == "needs_mapping"


def test_a_listing_without_a_date_asks_for_it(portal: Portal, tmp_path: Path) -> None:
    _open(portal)
    path = _units(tmp_path, header=list(UNIT_HEADER), title=[["Units"], [], []])
    batch_id = _upload(portal, path)
    assert _get(portal, str(batch_id))["status"] == "needs_mapping"
    page = _get(portal, f"{batch_id}/columns")
    assert page["needs_report_date"] is True
    body = _chosen(page)
    assert "date" in _post(portal, batch_id, body, 422)["title"]
    _post(portal, batch_id, {**body, "report_date": "2026-11-26T11:02"})
    # 11:02 in Athens in November is 09:02 UTC.
    assert _get(portal, str(batch_id))["snapshot_at"] == "2026-11-26T09:02:00Z"


def test_an_ax_csv_without_its_business_line_asks_for_it(portal: Portal, tmp_path: Path) -> None:
    from app.imports.workbook import read_workbook
    from tests.unit.imports.test_csv import _write_csv

    _open(portal)
    sheet = next(s for s in read_workbook(FIXTURES / "ax.xlsx") if s.name == "49")
    path = _write_csv(tmp_path / "ax.csv", sheet, encoding="utf-8", delimiter=";")
    batch_id = _upload(portal, path)
    page = _get(portal, f"{batch_id}/columns")
    assert (page["source_type"], page["needs_ax_entity"]) == ("ax", True)
    body = _chosen(page)
    assert "business line" in _post(portal, batch_id, body, 422)["title"]
    _post(portal, batch_id, {**body, "ax_entity": "49"})
    batch = _get(portal, str(batch_id))
    assert (batch["status"], batch["ax_entity"]) == ("needs_review", "49")


def test_a_match_the_file_does_not_bear_out_goes_back_to_the_person(
    portal: Portal, tmp_path: Path
) -> None:
    """Read once, matched again as something its values contradict: the first rows are gone and
    the page can be opened again."""
    _open(portal)
    names = {"IMEI": "Device ID", "Company": "Client"}
    batch_id = _upload(portal, _renamed(tmp_path, "invoice_3dt.xlsx", header_row=1, names=names))
    body = _chosen(_get(portal, f"{batch_id}/columns"))
    _post(portal, batch_id, body)
    assert _get(portal, str(batch_id))["status"] == "needs_review"
    portal.query("INSERT INTO core.period (period) VALUES ('2026-08-01') RETURNING id")
    portal.query("UPDATE staging.import_batch SET period = '2026-08-01' RETURNING id")
    _post(portal, batch_id, body)
    batch = _get(portal, str(batch_id))
    assert (batch["status"], batch["row_count"]) == ("needs_mapping", None)
    assert portal.query("SELECT count(*) FROM staging.td_invoice_line") == [(0,)]
    (issue,) = _get(portal, f"{batch_id}/issues")["items"]
    assert issue["code"] == "period_mismatch"
    _get(portal, f"{batch_id}/columns")


def test_who_may_match(portal: Portal, tmp_path: Path) -> None:
    _open(portal)
    batch_id = _upload(portal, _units(tmp_path))
    body = _chosen(_get(portal, f"{batch_id}/columns"))
    for role in ("viewer", "operations", "auditor"):
        _get(portal, f"{batch_id}/columns", 403, role)
        _post(portal, batch_id, body, 403, role)
    _get(portal, "999/columns", 404)


def test_a_match_is_audited_without_headings_or_values(portal: Portal, tmp_path: Path) -> None:
    _open(portal)
    batch_id = _upload(portal, _units(tmp_path))
    page = _get(portal, f"{batch_id}/columns")
    before = len(portal.audit())
    body = _chosen(page)
    _post(portal, batch_id, body)
    (row,) = [r for r in portal.audit()[before:] if r["action"].startswith("import.")]
    assert (row["action"], row["entity_id"]) == ("import.match", str(batch_id))
    assert row["actor_id"] == portal.user_ids["analyst"]
    assert row["after"] == {
        "status": "uploaded",
        "source_type": "unit_listing",
        "matched_columns": len(body["columns"]),
    }
    assert "Client" not in str(row) and "Acme" not in str(row)
    # The examples are on the page only: no table keeps them.
    assert "Acme" not in str(portal.query("SELECT to_jsonb(m) FROM core.import_match m"))
    assert "Acme" not in str(portal.query("SELECT column_match FROM staging.import_batch"))


def test_the_customer_invoices_report_fails_with_an_explanation(
    portal: Portal, tmp_path: Path
) -> None:
    _open(portal)
    header = ["Τιμολόγιο", "Ημερομηνία", "Κωδ. Πελάτη", "Επωνυμία Πελάτη", "Καθαρή Αξία", "ΦΠΑ"]
    path = write_xlsx(tmp_path / "t.xlsx", {"S": [header, ["ΤΠ-1", "01/10/2026", "C", "X", 1, 2]]})
    batch_id = _upload(portal, path)
    assert _get(portal, str(batch_id))["status"] == "failed"
    (issue,) = _get(portal, f"{batch_id}/issues")["items"]
    assert issue["code"] == "customer_invoices" and "AX agreements" in issue["message"]
    _get(portal, f"{batch_id}/columns", 409)


def test_renamed_files_matched_by_hand_give_every_figure_again(
    portal: Portal, tmp_path: Path
) -> None:
    first = _snapshot(portal, _ran(portal))
    with portal.client("billing_manager") as c:
        assert c.delete("/api/v1/periods/2026-11").status_code == 200
    _open(portal)
    for name, names in RENAMES.items():
        row = 4 if name == "unit_listing.xlsx" else 1
        batch_id = _upload(portal, _renamed(tmp_path, name, header_row=row, names=names))
        assert _get(portal, str(batch_id))["status"] == "needs_mapping", name
        page = _get(portal, f"{batch_id}/columns")
        body = _chosen(page)
        assert set(names.values()) <= set(body["columns"].values()), name
        _post(portal, batch_id, body)
        with portal.client("billing_manager") as c:
            confirmed = c.post(f"/api/v1/imports/{batch_id}/confirm")
        assert confirmed.status_code == 200, confirmed.text
    assert _snapshot(portal, _ran(portal, upload=False)) == first


def test_removing_a_file_keeps_the_match_it_taught(portal: Portal, tmp_path: Path) -> None:
    _open(portal)
    batch_id = _upload(portal, _units(tmp_path))
    _post(portal, batch_id, _chosen(_get(portal, f"{batch_id}/columns")))
    with portal.client("billing_manager") as c:
        assert c.delete(f"/api/v1/imports/{batch_id}").status_code == 200
    again = _upload(portal, _units(tmp_path))
    assert _get(portal, str(again))["column_match"]["how"] == "saved"
    assert portal.query("SELECT DISTINCT period FROM staging.import_batch") == [
        (date(2026, 11, 1),)
    ]
