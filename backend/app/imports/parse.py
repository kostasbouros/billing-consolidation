"""One entry point: read a file (.xlsx or .csv), detect its source, parse it.

A CSV has no sheet names, so the upload supplies what they would have said: the billing
month for a 3DT invoice, the business line (41 or 49) for AX. A CSV invoice's period is then
checked against its End Utc dates (the end of the billed window). The delimiter is the first of
; tab , that makes the header row a known source.
"""

import calendar
from dataclasses import replace
from datetime import date
from pathlib import Path

from app.imports.ax import AxFile, parse_ax
from app.imports.detect import detect
from app.imports.errors import ImportFileError, UnknownSourceError
from app.imports.invoice import InvoiceFile, parse_invoice
from app.imports.profiles import AX, PROFILES, Profile
from app.imports.units import UnitListing, parse_unit_listing
from app.imports.workbook import CSV_DELIMITERS, Sheet, csv_sheet, read_csv, read_workbook

Parsed = InvoiceFile | AxFile | UnitListing


def _month_sheet_name(period: str) -> str:
    year, month = (int(p) for p in period.split("-"))
    return f"{calendar.month_name[month]} {year}"


def _check_invoice_dates(invoice: InvoiceFile, file_name: str) -> None:
    """Most dated lines of a CSV invoice must end in its period. End Utc is the end of the
    billed window: a day in the month, or 00:00 on the 1st of the next month."""
    year, month = (int(p) for p in invoice.period.split("-"))
    first = date(year, month, 1)
    after = date(year + month // 12, month % 12 + 1, 1)
    ends = [line.end_utc.date() for line in invoice.lines if line.end_utc is not None]
    outside = sum(1 for e in ends if not first <= e <= after)
    if ends and outside * 2 > len(ends):
        raise ImportFileError(
            f"{file_name}: {outside} of {len(ends)} lines end outside {invoice.period}; "
            "is this the right period?",
            code="period_mismatch",
        )


def _detect_csv(text: str, name: str, file_name: str) -> tuple[Profile, str]:
    header_rows = max(p.header_row for p in PROFILES)
    first_error: UnknownSourceError | None = None
    for delimiter in CSV_DELIMITERS:
        try:
            head = csv_sheet(text, name, delimiter, limit=header_rows)
            return detect([head], file_name=file_name), delimiter
        except UnknownSourceError as exc:
            first_error = first_error or exc
    assert first_error is not None
    raise first_error


def _parse_csv(path: Path, period: str | None, ax_entity: str | None) -> Parsed:
    text, issues = read_csv(path)
    profile, delimiter = _detect_csv(text, path.stem, path.name)
    sheet = csv_sheet(text, path.stem, delimiter)
    result: Parsed
    match profile.source:
        case "invoice_3dt":
            if period is None:
                raise ImportFileError(
                    f"{path.name}: a CSV invoice needs the billing period chosen at upload",
                    code="period_required",
                )
            invoice = parse_invoice(
                [Sheet(_month_sheet_name(period), sheet.rows)], file_name=path.name
            )
            _check_invoice_dates(invoice, path.name)
            result = invoice
        case "ax":
            if ax_entity not in AX.sheet_labels:
                known = ", ".join(AX.sheet_labels)
                raise ImportFileError(
                    f"{path.name}: an AX CSV needs its business line chosen at upload ({known})",
                    code="ax_entity_required",
                )
            result = parse_ax([Sheet(ax_entity, sheet.rows)], file_name=path.name)
        case "unit_listing":
            result = parse_unit_listing([sheet], file_name=path.name)
    return replace(result, issues=[*issues, *result.issues])


def parse_file(path: Path, *, period: str | None = None, ax_entity: str | None = None) -> Parsed:
    if path.suffix.lower() == ".csv":
        return _parse_csv(path, period, ax_entity)
    sheets = read_workbook(path)
    match detect(sheets, file_name=path.name).source:
        case "invoice_3dt":
            return parse_invoice(sheets, file_name=path.name)
        case "ax":
            return parse_ax(sheets, file_name=path.name)
        case "unit_listing":
            return parse_unit_listing(sheets, file_name=path.name)
