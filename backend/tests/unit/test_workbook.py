"""The xlsx export (Phase 4 spec): today's workbook sheets and headers, filled from the engine.

Headers are compared with tests/fixtures/workbook_headers.json, made by the owner from
Reconciliation_2026-11_Greece.xlsx. Cell values are worked out by hand on five devices.
"""

import json
from pathlib import Path
from typing import Any

from openpyxl import Workbook

from app.exports.workbook import build_workbook
from app.recon.engine import DeviceResult, Outcome
from app.recon.period import Period

NOV = Period.parse("2026-11")
HEADERS = json.loads(
    (Path(__file__).resolve().parents[1] / "fixtures" / "workbook_headers.json").read_text(
        encoding="utf-8"
    )
)
# Every outcome but the one that no figure counts (ADR 0015).
OUTCOMES = [o.value for o in Outcome if o is not Outcome.INACTIVE_NOT_BILLED]


def _device(key: str, outcome: Outcome, **kw: Any) -> DeviceResult:
    return DeviceResult(key, outcome, **kw)


# D1 matched by id (Greek, customer C1 'Acme SA'); D2 unexplained and silent (Greek, 3DT company
# ACME, plate XYZ1234); D3 ax_only on the same plate (customer C9 'Nine SA'); D4 matched by id,
# international (C5); D5 routes (Greek, company ROUTER).
DEVICES = [
    _device(
        "D1",
        Outcome.MATCHED_ID,
        on_invoice=True,
        on_ax=True,
        customer_id="C1",
        customer_from_ax=True,
        td_region="greece",
        td_company="ACME",
        ax_billing_customer_code="C1",
        ax_billing_customer_name="Acme SA",
    ),
    _device(
        "D2",
        Outcome.UNEXPLAINED,
        on_invoice=True,
        customer_id="ACME",
        td_region="greece",
        td_company="ACME",
        td_unit_name="XYZ 1234 Opel",
        probable_swap=True,
        last_data_days=100,
        unit_status="Active",
    ),
    _device(
        "D3",
        Outcome.AX_ONLY,
        on_ax=True,
        customer_id="C9",
        customer_from_ax=True,
        ax_billing_customer_code="C9",
        ax_billing_customer_name="Nine SA",
        ax_vehicle="XYZ-1234",
        probable_swap=True,
    ),
    _device(
        "D4",
        Outcome.MATCHED_ID,
        on_invoice=True,
        on_ax=True,
        customer_id="C5",
        customer_from_ax=True,
        td_region="international",
        td_company="FOREIGN",
        ax_billing_customer_code="C5",
        ax_billing_customer_name="Foreign SA",
    ),
    _device(
        "D5",
        Outcome.ROUTES,
        on_invoice=True,
        customer_id="ROUTER",
        td_region="greece",
        td_company="ROUTER",
    ),
]


NAMES = {"g": "Group", "f": "=1+1", "unused": "Unused"}
DISTRIBUTORS = {"G1": "Kenya", "G2": "Austria", "G4": "Kenya"}  # by device


def _rows(book: Workbook, sheet: str) -> list[list[Any]]:
    return [list(row) for row in book[sheet].iter_rows(values_only=True)]


def _build(devices: list[DeviceResult] = DEVICES, region: str = "all") -> Workbook:
    return build_workbook(
        devices,
        period=NOV,
        region=region,
        silent_unit_days=90,
        category_names=NAMES,
        distributors=DISTRIBUTORS,
    )


def test_sheet_names_and_headers_equal_todays_workbook() -> None:
    book = _build()
    assert book.sheetnames == [s["name"] for s in HEADERS["sheets"]]
    for sheet in HEADERS["sheets"]:
        header = _rows(book, sheet["name"])[0]
        if sheet["name"] == "By region":
            # The owner's choice: outcome columns use the engine's outcome names.
            assert header == ["region", *OUTCOMES, "Total"]
            assert (header[0], header[-1]) == (sheet["header"][0], sheet["header"][-1])
        else:
            assert header == sheet["header"], sheet["name"]


def test_header_rows_are_frozen_and_filtered() -> None:
    book = _build()
    for ws in book.worksheets:
        assert ws.freeze_panes == "A2"
        assert ws.auto_filter.ref == ws.dimensions


def test_by_region_counts_every_outcome() -> None:
    rows = _rows(_build(), "By region")[1:]
    assert rows == [
        ["greece", 1, 0, 1, 0, 0, 0, 0, 1, 0, 0, 3],
        ["international", 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
        ["not_on_3dt", 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 1],
        ["Total", 2, 0, 1, 0, 0, 0, 0, 1, 1, 0, 5],
    ]


def test_the_region_filter_keeps_that_regions_3dt_devices_and_those_on_no_invoice() -> None:
    book = _build(region="greece")
    keys = {row[0] for row in _rows(book, "Device detail")[1:]}
    assert keys == {"D1", "D2", "D3", "D5"}  # D4 is international
    assert [r[0] for r in _rows(book, "By region")[1:]] == ["greece", "not_on_3dt", "Total"]
    assert {r[0] for r in _rows(book, "Customer name map")[1:]} == {"ACME"}


def test_by_customer_rows_follow_the_old_columns() -> None:
    rows = _rows(_build(), "By customer")
    header, body = rows[0], rows[1:]
    by_name = {r[0]: dict(zip(header, r, strict=True)) for r in body}
    assert [r[0] for r in body][:2] == ["ACME", "Nine SA"]  # most unexplained, then ax_only
    acme = by_name["ACME"]
    assert (acme["td_units"], acme["ax_units"], acme["td_only"], acme["ax_only"]) == (1, 0, 1, 0)
    assert (acme["gap_3dT_minus_AX"], acme["flag"]) == (1, "3dt_bills_more")
    assert (acme["probable_swaps"], acme["td_only_silent_90d"]) == (1, 1)
    assert (acme["regions"], acme["td_names"]) == ("greece", "ACME")
    assert acme["ax_vehicles_without_serial"] is None  # not produced by the engine
    nine = by_name["Nine SA"]
    assert (nine["ax_units"], nine["ax_only"], nine["gap_3dT_minus_AX"]) == (1, 1, -1)
    assert nine["flag"] == "ax_bills_more"
    assert by_name["Acme SA"]["matched"] == 1


def test_device_detail_columns() -> None:
    rows = _rows(_build(), "Device detail")
    header = rows[0]
    by_key = {r[0]: dict(zip(header, r, strict=True)) for r in rows[1:]}
    assert [r[1] for r in rows[1:]] == sorted(r[1] for r in rows[1:])  # sorted by status
    d2 = by_key["D2"]
    assert (d2["status"], d2["customer"], d2["region"]) == ("unexplained", "ACME", "greece")
    assert (d2["days_silent"], d2["probable_swap"], d2["us_Status"]) == (100, True, "Active")
    assert d2["3dT active hours"] is None and d2["grp"] is None  # not produced by the engine
    assert by_key["D3"]["region"] == "not_on_3dt"
    assert by_key["D3"]["customer"] == "Nine SA"
    assert by_key["D1"]["AX billing customer"] == "Acme SA"


def test_probable_swaps_pair_the_3dt_device_with_the_ax_device_on_the_same_plate() -> None:
    rows = _rows(_build(), "Probable swaps")
    assert rows[1:] == [["D2", "XYZ 1234 Opel", "ACME", "D3", "XYZ-1234", "Nine SA", "XYZ1234"]]


def test_customer_name_map_counts_matched_pairs_most_first() -> None:
    twin = _device(
        "D6",
        Outcome.MATCHED_ID,
        on_invoice=True,
        on_ax=True,
        customer_id="C1",
        customer_from_ax=True,
        td_region="greece",
        td_company="ACME",
        ax_billing_customer_name="Acme SA",
    )
    rows = _rows(_build([*DEVICES, twin]), "Customer name map")
    assert rows[1:] == [["ACME", "Acme SA", 2], ["FOREIGN", "Foreign SA", 1]]


def test_summary_counts() -> None:
    summary = {row[0]: row[1] for row in _rows(_build(), "Summary")[1:]}
    assert summary["Period"] == "2026-11"
    assert summary["Scope"] == "all"
    assert summary["3DT invoiced devices"] == 4
    assert summary["AX charged devices"] == 3
    assert summary["matched_id (3DT devices)"] == 2
    assert summary["unexplained (3DT devices)"] == 1
    assert summary["ax_only (AX devices)"] == 1
    assert summary["Probable device swaps (devices)"] == 2
    assert summary["Unexplained, silent over 90 days"] == 1


def test_text_that_looks_like_a_formula_stays_text() -> None:
    evil = _device("D7", Outcome.ROUTES, on_invoice=True, td_company="=1+1", customer_id="=1+1")
    book = _build([evil])
    cell = next(c for c in book["Device detail"][2] if c.value == "=1+1")
    assert cell.data_type == "s"


def test_an_inactive_unbilled_device_is_only_a_detail_row_and_one_summary_line() -> None:
    left_out = _device(
        "D8",
        Outcome.INACTIVE_NOT_BILLED,
        on_invoice=True,
        customer_id="ACME",
        td_region="international",
        td_company="ACME",
        unit_status="Inactive",
    )
    book = _build([*DEVICES, left_out])
    for sheet in ("By region", "By customer", "Probable swaps", "Customer name map"):
        assert _rows(book, sheet) == _rows(_build(), sheet), sheet
    summary = {row[0]: row[1] for row in _rows(book, "Summary")[1:]}
    assert summary["3DT invoiced devices"] == 4
    assert summary["inactive_not_billed (on the 3DT invoice, left out of every figure)"] == 1
    assert "D8" in {row[0] for row in _rows(book, "Device detail")[1:]}


def _own(key: str, outcome: Outcome, category: str = "g", **kw: Any) -> DeviceResult:
    return _device(key, outcome, category=category, customer_id="C1", customer_from_ax=True, **kw)


# Category g: one matched device, one own-category device on each side, one inactive.
IN_GROUP = [
    _own("G1", Outcome.MATCHED_ID, on_invoice=True, on_ax=True, td_region="greece"),
    _own("G2", Outcome.OWN_CATEGORY, on_invoice=True, td_region="greece"),
    _own("G3", Outcome.OWN_CATEGORY, on_ax=True),
    _own("G4", Outcome.INACTIVE_NOT_BILLED, on_invoice=True, td_region="greece"),
]


def test_by_category_counts_each_outcome_and_leaves_inactive_devices_out() -> None:
    only_inactive = _own("F1", Outcome.INACTIVE_NOT_BILLED, "f", on_invoice=True)
    book = _build([*DEVICES, *IN_GROUP, only_inactive])
    rows = _rows(book, "By category")
    assert "inactive_not_billed" not in rows[0]
    (group,) = rows[1:]  # a category with no counted device has no row
    counted = {k: v for k, v in zip(rows[0], group, strict=True) if v}
    assert counted == {
        "category": "Group",
        "matched_id": 1,
        "own_category": 2,
        "Total": 3,
    }


def test_the_category_is_named_in_device_detail_and_counted_by_customer() -> None:
    book = _build([*DEVICES, *IN_GROUP])
    detail = _rows(book, "Device detail")
    named = {r[0]: r[detail[0].index("category")] for r in detail[1:]}
    assert (named["G1"], named["G2"], named["D1"]) == ("Group", "Group", None)
    customers = _rows(book, "By customer")
    own = {r[0]: r[customers[0].index("own_category")] for r in customers[1:]}
    assert (own["Acme SA"], own["ACME"]) == (2, 0)


def test_by_distributor_counts_every_device_in_the_figures_once() -> None:
    book = _build(IN_GROUP)
    assert book.sheetnames[-1] == "By distributor"
    header, *rows = _rows(book, "By distributor")
    assert "inactive_not_billed" not in header
    counted = [{k: v for k, v in zip(header, r, strict=True) if v} for r in rows]
    assert counted == [
        {"distributor": "Austria", "own_category": 1, "Total": 1},
        {"distributor": "Kenya", "matched_id": 1, "Total": 1},  # G4 is in no figure
        {"distributor": "No distributor", "own_category": 1, "Total": 1},
    ]
    detail = _rows(book, "Device detail")
    assert detail[0][-1] == "distributor"
    assert {r[0]: r[-1] for r in detail[1:]} == {**DISTRIBUTORS, "G3": None}


def test_the_summary_counts_own_categories_on_both_sides() -> None:
    summary = {row[0]: row[1] for row in _rows(_build([*DEVICES, *IN_GROUP]), "Summary")[1:]}
    assert summary["own_category (3DT devices)"] == 1
    assert summary["own_category (AX devices)"] == 1


def test_a_category_name_that_looks_like_a_formula_stays_text() -> None:
    book = _build([_own("F1", Outcome.OWN_CATEGORY, "f", on_ax=True)])
    for sheet, column in (("By category", 1), ("Device detail", 20)):
        cell = book[sheet].cell(row=2, column=column)
        assert (cell.value, cell.data_type) == ("=1+1", "s"), sheet
