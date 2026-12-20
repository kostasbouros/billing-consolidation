from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from app.imports.errors import MissingColumnsError
from app.imports.profiles import Column, Profile
from app.imports.table import check_header, convert_cell, header_names, read_rows

ATHENS_WINTER = timezone(timedelta(hours=2))

PROFILE = Profile(
    source="invoice_3dt",
    header_row=1,
    signature=frozenset({"IMEI"}),
    columns=(Column("IMEI", "imei", "key"), Column("Company", "company")),
    dropped=frozenset({"Cost"}),
)


def test_header_names_trim_and_number_repeated_headers() -> None:
    assert header_names([" IMEI ", "Περιγραφή", None, "Περιγραφή", ""]) == [
        "IMEI",
        "Περιγραφή (1)",
        None,
        "Περιγραφή (2)",
        None,
    ]


def test_missing_required_column_names_file_sheet_row_and_column() -> None:
    with pytest.raises(MissingColumnsError) as caught:
        check_header(PROFILE, ["IMEI No", "Company"], file_name="inv.xlsx", sheet="November 2026")

    message = str(caught.value)
    assert "'IMEI'" in message
    assert "inv.xlsx" in message
    assert "November 2026" in message
    assert "row 1" in message
    assert caught.value.missing == ["IMEI"]


def test_unknown_column_is_a_warning_and_dropped_column_is_silent() -> None:
    index, issues = check_header(
        PROFILE, ["Company", "IMEI", "Cost", "Foo"], file_name="f.xlsx", sheet="S"
    )

    assert index == {"Company": 0, "IMEI": 1}
    assert [(i.code, i.severity, i.column) for i in issues] == [
        ("unknown_column", "warning", "Foo")
    ]


@pytest.mark.parametrize(
    ("kind", "value", "expected"),
    [
        ("text", "  Acme  ", "Acme"),
        ("text", "   ", None),
        ("text", 27032, "27032"),
        ("text", 3.0, "3"),
        ("key", 356812345678901, "356812345678901"),
        ("number", 720, 720),
        ("number", "95,5%", 95.5),
        ("date", datetime(2026, 12, 1, 0, 0), date(2026, 12, 1)),
        ("date", "01/12/2026", date(2026, 12, 1)),
        ("date", "1900-01-01", date(1900, 1, 1)),
        ("datetime_utc", datetime(2026, 11, 1, 8, 0), datetime(2026, 11, 1, 8, 0, tzinfo=UTC)),
        ("datetime_local", datetime(2026, 11, 26, 11, 2), datetime(2026, 11, 26, 9, 2, tzinfo=UTC)),
        ("elapsed_days", "595 days ago", 595),
        ("elapsed_days", "1 day ago", 1),
        ("elapsed_days", "3 hours ago", 0),
    ],
)
def test_convert_cell(kind: str, value: object, expected: object) -> None:
    assert convert_cell(kind, value, ATHENS_WINTER) == (expected, None)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("kind", "value", "code"),
    [
        ("key", 3.56812345678901e14, "key_scientific_notation"),
        ("number", "lots", "not_a_number"),
        ("date", "next week", "not_a_date"),
        ("datetime_utc", "soon", "not_a_date"),
        ("elapsed_days", "a while ago", "not_elapsed_time"),
    ],
)
def test_convert_cell_reports_bad_values(kind: str, value: object, code: str) -> None:
    assert convert_cell(kind, value, ATHENS_WINTER) == (None, code)  # type: ignore[arg-type]


def test_read_rows_skips_empty_rows_and_reports_issues_with_excel_row_numbers() -> None:
    index = {"IMEI": 0, "Company": 1}
    rows = [(356812345678901, "Acme"), (None, None), (1.5e14, "Beta")]

    parsed, issues = read_rows(PROFILE, index, rows, first_row=2, sheet="S", tz=None)

    assert parsed == [
        (2, {"imei": "356812345678901", "company": "Acme"}),
        (4, {"imei": None, "company": "Beta"}),
    ]
    assert [(i.code, i.row, i.column, i.sheet) for i in issues] == [
        ("key_scientific_notation", 4, "IMEI", "S")
    ]
    assert "150000000000000" not in issues[0].message
