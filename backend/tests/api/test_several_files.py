"""Several files of one kind in a month (owner's decision, 2026-12-24): a newer file updates the
rows it shares with an earlier one and adds the others; rows it does not have stay. The staged
files themselves never change, so removing the newer file brings the earlier rows back."""

import asyncio
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from app.db.engine_inputs import ax_from_batches, invoices_from_batches, units_from_batches
from app.imports.workbook import read_workbook
from tests.api.portal import Portal
from tests.api.test_connections_api import _row, _widget
from tests.api.test_review_api import _load
from tests.api.test_upload_api import FIXTURES, _open
from tests.unit.imports.xlsx import (
    AX_HEADER,
    INVOICE_HEADER,
    UNIT_HEADER,
    UNIT_PREAMBLE,
    write_xlsx,
)

NOV = "2026-11"
Values = dict[str, object]


def _rows(header: Sequence[str], lines: Sequence[Values]) -> list[list[object]]:
    return [list(header), *([v.get(h) for h in header] for v in lines)]


def _confirmed(portal: Portal, path: Path) -> int:
    with portal.client("billing_manager") as c:
        batch_id = _load(c, portal, path, NOV)
        response = c.post(f"/api/v1/imports/{batch_id}/confirm")
        assert response.status_code == 200, response.text
    return batch_id


def _read[T](portal: Portal, read: Callable[..., Any], ids: list[int]) -> Any:
    async def go() -> Any:
        async with portal.sm() as db:
            return await read(db, ids)

    return asyncio.run(go())


def _run(portal: Portal, key: str = "k") -> dict[str, Any]:
    with portal.client("billing_manager") as c:
        response = c.post("/api/v1/runs", json={"period": NOV}, headers={"Idempotency-Key": key})
        assert response.status_code == 202, response.text
        portal.run_jobs()
        run: dict[str, Any] = c.get(f"/api/v1/runs/{response.json()['run_id']}").json()
    assert run["status"] == "succeeded", run
    return run


def _invoice(path: Path, *lines: tuple[str, str | None, str, float]) -> Path:
    rows = _rows(
        INVOICE_HEADER,
        [
            {"Invoice": n, "IMEI": i, "Service Name": s, "Active Hours": h, "Company": "X"}
            for n, i, s, h in lines
        ],
    )
    return write_xlsx(path, {"November 2026": rows})


def test_a_newer_invoice_file_updates_the_lines_it_shares(portal: Portal, tmp_path: Path) -> None:
    _open(portal)
    old = _confirmed(
        portal,
        _invoice(
            tmp_path / "a.xlsx",
            ("1", "AAA111", "Google", 1),
            ("1", "AAA111", "Tolls", 2),
            ("1", "BBB222", "Google", 3),
            ("1", None, "Google", 4),
        ),
    )
    new = _confirmed(
        portal,
        _invoice(
            tmp_path / "b.xlsx",
            (" 1", "aaa 111", "GOOGLE", 10),  # the same line, written differently
            ("2", "BBB222", "Google", 30),  # another invoice: another line
            ("1", "CCC333", "Google", 50),
        ),
    )
    invoices = _read(portal, invoices_from_batches, [old, new])
    hours = [[line.active_hours for line in i.lines] for i in invoices]
    assert hours == [[2, 3, 4], [10, 30, 50]]


def test_two_lines_of_one_file_with_the_same_key_both_stay(portal: Portal, tmp_path: Path) -> None:
    _open(portal)
    twice = _invoice(
        tmp_path / "a.xlsx", ("1", "AAA111", "Google", 1), ("1", "AAA111", "Google", 2)
    )
    (invoice,) = _read(portal, invoices_from_batches, [_confirmed(portal, twice)])
    assert [line.active_hours for line in invoice.lines] == [1, 2]


MAY = "31/05/2026"  # last invoiced in May: overdue in November


def _ax(path: Path, *lines: tuple[str, ...]) -> Path:
    rows = _rows(
        AX_HEADER,
        [
            {
                "Συμφωνία": a,
                "Αρ.Γρ.": n,
                "SERIAL": s,
                "PRODUCT": p,
                "Job Number": f"J{a}{n}{p}",
                "Ιδιότητα Γρ.": "ΧΡΕΩΣΗ",
                "Περ.Τιμ/σης": "Μηνιαίο",
                "Έναρξη Υπηρεσίας": "01/01/2025",
                "Ημ.Τελ.Τιμ.": last[0] if last else None,
            }
            for a, n, s, p, *last in lines
        ],
    )
    return write_xlsx(path, {"41": rows})


def test_a_newer_agreements_file_updates_the_lines_it_shares(
    portal: Portal, tmp_path: Path
) -> None:
    _open(portal)
    old = _confirmed(
        portal, _ax(tmp_path / "a.xlsx", ("A1", "1", "S1", "SAM"), ("A1", "2", "S2", "SAM"))
    )
    new = _confirmed(
        portal, _ax(tmp_path / "b.xlsx", ("A9", "1", "S9", "CIT"), ("A1", "1", "S1", "SFM"))
    )
    for order in ([old, new], [new, old]):  # the order given does not matter
        ax = _read(portal, ax_from_batches, order)
        # An updated line keeps its place, because the engine reads lines in order.
        assert [(x.agreement, x.line_no, x.product) for x in ax.lines] == [
            ("A1", "1", "SFM"),
            ("A1", "2", "SAM"),
            ("A9", "1", "CIT"),
        ]
        assert [i.code for i in ax.issues] == ["ax_duplicate_line"]


def _units(path: Path, day: str, *units: tuple[str | None, str, str]) -> Path:
    preamble: list[list[object]] = [[f"Unit Listing Report as at {day} 11:02"], *UNIT_PREAMBLE[1:]]
    lines: list[Values] = [
        {
            "Identifier": i,
            "Status": s,
            "Company": c,
            "Unit Name": "U",
            "Product Info": "P",
            "Last data received": "20/11/2026 10:00",
        }
        for i, s, c in units
    ]
    return write_xlsx(path, {"Units": [*preamble, *_rows(UNIT_HEADER, lines)]})


def test_the_unit_listing_with_the_newer_report_updates_the_units_it_shares(
    portal: Portal, tmp_path: Path
) -> None:
    _open(portal)
    newer = _confirmed(
        portal,
        _units(tmp_path / "b.xlsx", "26/11/2026", ("U1", "Inactive", "X"), ("U3", "Active", "X")),
    )
    # Sent later, but an older report: it only adds what the newer one lacks.
    older = _confirmed(
        portal,
        _units(tmp_path / "a.xlsx", "25/11/2026", ("u 1", "Active", "X"), ("U2", "Active", "X")),
    )
    listing = _read(portal, units_from_batches, [older, newer])
    assert [(u.identifier, u.status) for u in listing.units] == [
        ("U1", "Inactive"),
        ("U3", "Active"),
        ("U2", "Active"),
    ]
    assert f"{listing.snapshot_at:%d}" == "26"


def _cut(path: Path, tmp_path: Path, at: int) -> list[Path]:
    """The file's first sheet in two files: the rows before `at` and the rest."""
    (sheet, *_) = read_workbook(path)
    head = 4 if path.name.startswith("unit") else 1
    top = [list(r) for r in sheet.rows[:head]]
    body = [list(r) for r in sheet.rows[head:]]
    return [
        write_xlsx(tmp_path / f"{path.stem}{n}.xlsx", {sheet.name: [*top, *part]})
        for n, part in enumerate((body[:at], body[at:]))
    ]


def test_files_cut_in_two_give_the_hand_counted_totals(portal: Portal, tmp_path: Path) -> None:
    _open(portal)
    invoices = [_confirmed(portal, p) for p in _cut(FIXTURES / "invoice_3dt.xlsx", tmp_path, 200)]
    units = [_confirmed(portal, p) for p in _cut(FIXTURES / "unit_listing.xlsx", tmp_path, 60)]
    ax = _confirmed(portal, FIXTURES / "ax.xlsx")
    run = _run(portal)
    assert (run["td_batch_ids"], run["ax_batch_ids"]) == (invoices, [ax])
    assert sorted(run["unit_batch_ids"]) == units
    # Hand-counted in tests/fixtures/EXPECTED.md, as for the whole files.
    assert run["totals"]["td_devices"] == 157
    assert run["totals"]["td_outcomes"]["matched_id"] == 97


def test_connections_count_the_newer_line_only(portal: Portal, tmp_path: Path) -> None:
    _open(portal)
    for path in (FIXTURES / "invoice_3dt.xlsx", FIXTURES / "unit_listing.xlsx"):
        _confirmed(portal, path)
    _confirmed(portal, _ax(tmp_path / "a.xlsx", ("A1", "1", "S1", "SAM"), ("A1", "2", "S2", "SAM")))
    _confirmed(portal, _ax(tmp_path / "b.xlsx", ("A1", "1", "S1", "SFM")))
    run_id = _run(portal)["id"]
    products = _widget(portal, run_id, "connections_by_product")["products"]
    assert [(p["product"], p["ax"]) for p in products if p["ax"]] == [("SAM", 1), ("SFM", 1)]
    # Three job numbers were read; the one of the updated line counts no more.
    assert _row(_widget(portal, run_id, "connections_b2b"), "2026-11")[3] == 2


def test_an_overdue_line_points_at_the_file_it_was_read_from(
    portal: Portal, tmp_path: Path
) -> None:
    _open(portal)
    for path in (FIXTURES / "invoice_3dt.xlsx", FIXTURES / "unit_listing.xlsx"):
        _confirmed(portal, path)
    old = _confirmed(portal, _ax(tmp_path / "a.xlsx", ("A1", "1", "S1", "SAM", MAY)))
    # Row 2 of this file is another line than row 2 of the other.
    new = _confirmed(portal, _ax(tmp_path / "b.xlsx", ("A2", "1", "S2", "SAM", MAY)))
    run_id = _run(portal)["id"]
    rows = portal.query(
        "SELECT o.agreement, l.agreement, l.batch_id FROM recon.billing_overdue_line o "
        "LEFT JOIN staging.ax_agreement_line l ON l.id = o.ax_line_id WHERE o.run_id = :r",
        r=run_id,
    )
    assert sorted(rows) == [("A1", "A1", old), ("A2", "A2", new)]


def test_removing_the_older_unit_listing_takes_the_run_that_read_both(
    portal: Portal, tmp_path: Path
) -> None:
    _open(portal)
    for name in ("invoice_3dt.xlsx", "ax.xlsx"):
        _confirmed(portal, FIXTURES / name)
    both = [_confirmed(portal, p) for p in _cut(FIXTURES / "unit_listing.xlsx", tmp_path, 60)]
    run = _run(portal)
    (other,) = set(both) - {run["unit_batch_id"]}
    with portal.client("billing_manager") as c:
        assert c.get(f"/api/v1/imports/{other}/removal").json()["runs"] == 1
        assert c.delete(f"/api/v1/imports/{other}").status_code == 200
    assert portal.query("SELECT id FROM recon.recon_run") == []
