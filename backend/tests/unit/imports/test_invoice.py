from dataclasses import fields
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.imports.errors import ImportFileError, MissingColumnsError
from app.imports.invoice import InvoiceFile, InvoiceLine, parse_invoice
from app.imports.profiles import INVOICE_3DT
from app.imports.workbook import read_workbook
from tests.unit.imports.xlsx import INVOICE_HEADER, write_xlsx

START = datetime(2026, 11, 1, 0, 0)
END = datetime(2026, 11, 30, 23, 59)


def line(imei: object, company: str = "Acme", service: str = "Google") -> list[object]:
    # Invoice, Unit Name, IMEI, Company, Service Name, Hours, Active Hours, %, Start, End, Cost
    return [27032, "ΙΚΑ 1234", imei, company, service, 720, 700, 0.97, START, END, 9.99]


def parse(
    tmp_path: Path,
    rows: list[list[object]],
    sheet: str = "November 2026",
    header: list[str] = INVOICE_HEADER,
) -> InvoiceFile:
    path = write_xlsx(tmp_path / "inv.xlsx", {sheet: [header, *rows]})
    return parse_invoice(read_workbook(path), file_name="inv.xlsx")


def test_line_fields_are_the_profile_fields() -> None:
    names = [f.name for f in fields(InvoiceLine)]
    assert names == ["source_row", *(c.field for c in INVOICE_3DT.columns)]


def test_period_comes_from_the_sheet_name(tmp_path: Path) -> None:
    assert parse(tmp_path, [line(356812345678901)]).period == "2026-11"


def test_reads_lines_with_text_keys_and_utc_times(tmp_path: Path) -> None:
    result = parse(tmp_path, [line(356812345678901), line(None, service="SVR")])

    first, second = result.lines
    assert first.source_row == 2
    assert first.invoice == "27032"
    assert first.imei == "356812345678901"
    assert first.start_utc == datetime(2026, 11, 1, tzinfo=UTC)
    assert second.imei is None
    assert second.service_name == "SVR"
    assert result.issues == []


def test_a_sheet_name_that_is_not_a_month_stops_the_import(tmp_path: Path) -> None:
    with pytest.raises(ImportFileError, match="Sheet1"):
        parse(tmp_path, [line(1)], sheet="Sheet1")


def test_renamed_imei_column_stops_the_import(tmp_path: Path) -> None:
    renamed = ["IMEI No" if h == "IMEI" else h for h in INVOICE_HEADER]

    with pytest.raises(MissingColumnsError, match="'IMEI'"):
        parse(tmp_path, [line(1)], header=renamed)


def test_extra_column_is_a_warning(tmp_path: Path) -> None:
    result = parse(tmp_path, [[*line(1), "x"]], header=[*INVOICE_HEADER, "Foo"])

    assert [(i.code, i.column) for i in result.issues] == [("unknown_column", "Foo")]
    assert len(result.lines) == 1
