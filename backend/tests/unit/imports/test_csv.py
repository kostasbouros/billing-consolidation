"""CSV uploads (owner, 2026-12-20): one sheet, same parsers as .xlsx, every cell text.

Each fixture workbook is written out as CSV here and must parse to the same records.
"""

import csv
from datetime import date, datetime
from pathlib import Path

import pytest

from app.imports.ax import AxFile
from app.imports.errors import ImportFileError
from app.imports.invoice import InvoiceFile
from app.imports.parse import parse_file
from app.imports.units import UnitListing
from app.imports.workbook import Sheet, read_csv, read_workbook

FIXTURES = Path(__file__).parents[2] / "fixtures"


def _cell(value: object) -> str:
    """What an export tool writes: dates as text, numbers as plain digits, blanks empty."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    return str(value)


def _write_csv(path: Path, sheet: Sheet, *, encoding: str, delimiter: str) -> Path:
    with path.open("w", encoding=encoding, newline="") as f:
        writer = csv.writer(f, delimiter=delimiter)
        for row in sheet.rows:
            writer.writerow([_cell(v) for v in row])
    return path


def _only_sheet(name: str, sheet_name: str | None = None) -> Sheet:
    sheets = read_workbook(FIXTURES / name)
    return sheets[0] if sheet_name is None else next(s for s in sheets if s.name == sheet_name)


def test_an_invoice_csv_in_utf8_with_tabs_parses_like_the_workbook(tmp_path: Path) -> None:
    path = _write_csv(
        tmp_path / "invoice.csv",
        _only_sheet("invoice_3dt.xlsx"),
        encoding="utf-8",
        delimiter="\t",
    )
    from_xlsx = parse_file(FIXTURES / "invoice_3dt.xlsx")
    from_csv = parse_file(path, period="2026-11")
    assert isinstance(from_xlsx, InvoiceFile) and isinstance(from_csv, InvoiceFile)
    assert from_csv.period == "2026-11"
    assert from_csv.lines == from_xlsx.lines


def test_an_ax_csv_in_windows_1253_with_commas_parses_like_its_sheet(tmp_path: Path) -> None:
    path = _write_csv(
        tmp_path / "ax41.csv", _only_sheet("ax.xlsx", "41"), encoding="cp1253", delimiter=","
    )
    from_xlsx = parse_file(FIXTURES / "ax.xlsx")
    from_csv = parse_file(path, ax_entity="41")
    assert isinstance(from_xlsx, AxFile) and isinstance(from_csv, AxFile)
    assert from_csv.lines == [line for line in from_xlsx.lines if line.ax_entity == "41"]
    assert [i.code for i in from_csv.issues if i.code == "csv_windows_1253"] == ["csv_windows_1253"]


def test_a_unit_listing_csv_in_utf8_bom_with_semicolons_parses_like_the_workbook(
    tmp_path: Path,
) -> None:
    path = _write_csv(
        tmp_path / "units.csv",
        _only_sheet("unit_listing.xlsx"),
        encoding="utf-8-sig",
        delimiter=";",
    )
    from_xlsx = parse_file(FIXTURES / "unit_listing.xlsx")
    from_csv = parse_file(path)
    assert isinstance(from_xlsx, UnitListing) and isinstance(from_csv, UnitListing)
    assert from_csv.snapshot_at == from_xlsx.snapshot_at
    assert from_csv.units == from_xlsx.units


def test_an_imei_that_excel_wrote_in_scientific_notation_is_an_issue_not_a_key(
    tmp_path: Path,
) -> None:
    sheet = _only_sheet("invoice_3dt.xlsx")
    imei_col = list(sheet.rows[0]).index("IMEI")
    rows = [list(r) for r in sheet.rows]
    rows[1][imei_col] = "3.56938E+14"
    path = _write_csv(
        tmp_path / "invoice.csv", Sheet(sheet.name, [tuple(r) for r in rows]),
        encoding="utf-8", delimiter=",",
    )  # fmt: skip
    parsed = parse_file(path, period="2026-11")
    assert isinstance(parsed, InvoiceFile)
    assert parsed.lines[0].imei is None
    issue = next(i for i in parsed.issues if i.row == 2 and i.column == "IMEI")
    assert issue.code == "key_scientific_notation"


def test_a_file_in_neither_encoding_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "bad.csv"
    path.write_bytes(b"IMEI,Company\n\xff\xd2,x\n")
    with pytest.raises(ImportFileError, match="UTF-8 or Windows-1253") as caught:
        read_csv(path)
    assert caught.value.code == "csv_encoding"


def test_an_invoice_csv_needs_the_upload_period(tmp_path: Path) -> None:
    path = _write_csv(
        tmp_path / "invoice.csv", _only_sheet("invoice_3dt.xlsx"), encoding="utf-8", delimiter=","
    )
    with pytest.raises(ImportFileError) as caught:
        parse_file(path)
    assert caught.value.code == "period_required"


def test_an_ax_csv_needs_its_business_line(tmp_path: Path) -> None:
    path = _write_csv(
        tmp_path / "ax.csv", _only_sheet("ax.xlsx", "49"), encoding="utf-8", delimiter=","
    )
    with pytest.raises(ImportFileError) as caught:
        parse_file(path)
    assert caught.value.code == "ax_entity_required"


def test_a_unit_listing_csv_without_its_title_rows_is_refused(tmp_path: Path) -> None:
    sheet = _only_sheet("unit_listing.xlsx")
    path = _write_csv(
        tmp_path / "units.csv", Sheet(sheet.name, sheet.rows[3:]), encoding="utf-8", delimiter=","
    )
    with pytest.raises(ImportFileError):
        parse_file(path)


def test_a_csv_whose_header_is_no_known_source_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "other.csv"
    path.write_text("a;b;c\n1;2;3\n", encoding="utf-8")
    with pytest.raises(ImportFileError) as caught:
        parse_file(path)
    assert caught.value.code == "unknown_source"


def test_an_invoice_csv_uploaded_for_the_wrong_month_is_refused(tmp_path: Path) -> None:
    # The fixture's End Utc dates are in November 2026 or on 1 December 2026.
    path = _write_csv(
        tmp_path / "invoice.csv", _only_sheet("invoice_3dt.xlsx"), encoding="utf-8", delimiter=","
    )
    with pytest.raises(ImportFileError) as caught:
        parse_file(path, period="2026-10")
    assert caught.value.code == "period_mismatch"
