"""Preview, confirm and supersede (plan 5 steps 6-7, Phase 3 spec)."""

from collections.abc import Sequence
from pathlib import Path

from fastapi.testclient import TestClient

from tests.api.portal import Portal
from tests.api.test_upload_api import _files, _open, _upload
from tests.unit.imports.xlsx import INVOICE_HEADER, write_xlsx

# Synthetic invoices. October: devices A B C of companies X Y. November: B C D E of Y Z,
# plus a row with no IMEI. So November has 2 new devices (D, E), 1 removed (A), 1 new
# company (Z), 4 unique devices and 1 blank-key row in 5 rows.
OCTOBER = [("AAA111", "X"), ("BBB222", "X"), ("CCC333", "Y")]
NOVEMBER = [("BBB222", "Y"), ("CCC333", "Y"), ("DDD444", "Z"), ("EEE555", "Z"), (None, "Z")]


def _invoice(
    folder: Path,
    sheet: str,
    lines: Sequence[tuple[str | None, str]],
    number: str = "1",
    name: str | None = None,
) -> Path:
    rows: list[list[object]] = [list(INVOICE_HEADER)]
    for imei, company in lines:
        values = {"Invoice": number, "IMEI": imei, "Company": company, "Service Name": "Google"}
        rows.append([values.get(h) for h in INVOICE_HEADER])
    name = name or sheet.replace(" ", "_") + ".xlsx"
    return write_xlsx(folder / name, {sheet: rows})


def _load(c: TestClient, portal: Portal, path: Path, period: str) -> int:
    batch_id: int = _upload(c, _files(path.name, folder=path.parent), period=period).json()[
        "batches"
    ][0]["batch_id"]
    portal.run_jobs()
    return batch_id


def test_the_preview_counts_rows_devices_and_blank_keys(portal: Portal) -> None:
    _open(portal)
    with portal.client("analyst") as c:
        batch_id = _upload(c, _files("invoice_3dt.xlsx")).json()["batches"][0]["batch_id"]
        portal.run_jobs()
        preview = c.get(f"/api/v1/imports/{batch_id}/preview").json()
    # tests/fixtures/expected_counts.json, invoice
    assert preview["rows_read"] == 311
    assert preview["rows_rejected"] == 0
    assert preview["unique_devices"] == 169
    assert preview["blank_key_rows"] == 10
    assert preview["rows_per_sheet"] == {"November 2026": 311}
    assert preview["previous"] is None


def test_the_ax_preview_counts_each_sheet(portal: Portal) -> None:
    _open(portal)
    with portal.client("analyst") as c:
        batch_id = _upload(c, _files("ax.xlsx")).json()["batches"][0]["batch_id"]
        portal.run_jobs()
        preview = c.get(f"/api/v1/imports/{batch_id}/preview").json()
    assert preview["rows_per_sheet"] == {"41": 130, "49": 103}
    assert preview["blank_key_rows"] == 6 + 2  # blank SERIAL rows per sheet


def test_the_preview_compares_with_the_previous_period(portal: Portal, tmp_path: Path) -> None:
    _open(portal, "2026-10")
    _open(portal, "2026-11")
    with portal.client("billing_manager") as c:
        october = _load(c, portal, _invoice(tmp_path, "October 2026", OCTOBER), "2026-10")
        assert c.post(f"/api/v1/imports/{october}/confirm").status_code == 200
        november = _load(c, portal, _invoice(tmp_path, "November 2026", NOVEMBER), "2026-11")
        preview = c.get(f"/api/v1/imports/{november}/preview").json()
    assert preview["previous"] == {
        "period": "2026-10",
        "batch_ids": [october],
        "new_devices": 2,
        "removed_devices": 1,
        "new_companies": 1,
    }
    assert (preview["unique_devices"], preview["blank_key_rows"]) == (4, 1)


def test_warnings_are_counted_by_code(portal: Portal, tmp_path: Path) -> None:
    _open(portal)
    path = _invoice(tmp_path, "November 2026", NOVEMBER)
    with portal.client("analyst") as c:
        batch_id = _load(c, portal, path, "2026-11")
        preview = c.get(f"/api/v1/imports/{batch_id}/preview").json()
        issues = c.get(f"/api/v1/imports/{batch_id}/issues").json()["items"]
    expected: dict[tuple[str, str], int] = {}
    for i in issues:
        expected[(i["severity"], i["code"])] = expected.get((i["severity"], i["code"]), 0) + 1
    assert {(w["severity"], w["code"]): w["count"] for w in preview["issues_by_code"]} == expected


def test_confirm_makes_a_batch_ready_once(portal: Portal) -> None:
    _open(portal)
    with portal.client("billing_manager") as c:
        batch_id = _upload(c, _files("ax.xlsx")).json()["batches"][0]["batch_id"]
        assert c.post(f"/api/v1/imports/{batch_id}/confirm").status_code == 409  # not loaded
        portal.run_jobs()
        confirmed = c.post(f"/api/v1/imports/{batch_id}/confirm")
        again = c.post(f"/api/v1/imports/{batch_id}/confirm")
    assert confirmed.status_code == 200
    body = confirmed.json()
    assert (body["status"], body["confirmed_by"]) == ("ready", portal.user_ids["billing_manager"])
    assert again.status_code == 409


def test_an_analyst_cannot_confirm(portal: Portal) -> None:
    _open(portal)
    with portal.client("analyst") as c:
        batch_id = _upload(c, _files("ax.xlsx")).json()["batches"][0]["batch_id"]
        portal.run_jobs()
        assert c.post(f"/api/v1/imports/{batch_id}/confirm").status_code == 403


def test_supersede_keeps_the_old_rows_and_points_to_the_new_batch(
    portal: Portal, tmp_path: Path
) -> None:
    _open(portal)
    with portal.client("billing_manager") as c:
        old = _load(c, portal, _invoice(tmp_path, "November 2026", NOVEMBER), "2026-11")
        assert c.post(f"/api/v1/imports/{old}/confirm").status_code == 200
        new = _load(c, portal, Path("tests/fixtures/invoice_3dt.xlsx").resolve(), "2026-11")
        response = c.post(f"/api/v1/imports/{old}/supersede", json={"by": new})
        old_body = c.get(f"/api/v1/imports/{old}").json()
    assert response.status_code == 200
    assert (old_body["status"], old_body["superseded_by"]) == ("superseded", new)
    assert portal.query(
        "SELECT count(*) FROM staging.td_invoice_line WHERE batch_id = :b", b=old
    ) == [(5,)]


def test_supersede_needs_a_ready_batch_and_a_newer_one_of_the_same_source(
    portal: Portal,
) -> None:
    _open(portal)
    with portal.client("billing_manager") as c:
        batches = _upload(c, _files("invoice_3dt.xlsx", "ax.xlsx")).json()["batches"]
        invoice, ax = (b["batch_id"] for b in batches)
        portal.run_jobs()
        # Not ready yet.
        assert c.post(f"/api/v1/imports/{invoice}/supersede", json={"by": ax}).status_code == 409
        c.post(f"/api/v1/imports/{invoice}/confirm")
        # Another source.
        assert c.post(f"/api/v1/imports/{invoice}/supersede", json={"by": ax}).status_code == 409
        # Itself.
        same = c.post(f"/api/v1/imports/{invoice}/supersede", json={"by": invoice})
        assert same.status_code == 409
        assert c.post(f"/api/v1/imports/{invoice}/supersede", json={"by": 999}).status_code == 404


def test_an_invoice_is_compared_with_last_months_of_the_same_reseller(
    portal: Portal, tmp_path: Path
) -> None:
    _open(portal, "2026-10")
    _open(portal, "2026-11")
    with portal.client("billing_manager") as c:
        big, small = (
            _load(c, portal, _invoice(tmp_path, "October 2026", lines, n, f"{n}.xlsx"), "2026-10")
            for n, lines in (("1", OCTOBER), ("2", [("FFF666", "W"), ("GGG777", "W")]))
        )
        assert all(c.post(f"/api/v1/imports/{i}/confirm").status_code == 200 for i in (big, small))
        path = _invoice(tmp_path, "November 2026", [("GGG777", " w"), ("HHH888", "W")], "3")
        same = _load(c, portal, path, "2026-11")
        path = _invoice(tmp_path, "November 2026", [("JJJ999", "V")], "4", "new.xlsx")
        unknown = _load(c, portal, path, "2026-11")
        previous = c.get(f"/api/v1/imports/{same}/preview").json()["previous"]
        assert c.get(f"/api/v1/imports/{unknown}/preview").json()["previous"] is None
    assert previous == {
        "period": "2026-10",
        "batch_ids": [small],
        "new_devices": 1,
        "removed_devices": 1,
        "new_companies": 0,
    }
