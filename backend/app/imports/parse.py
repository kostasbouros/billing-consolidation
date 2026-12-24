"""One entry point: read a file (.xlsx or .csv), detect its source, parse it.

A CSV has no sheet names, so the upload supplies what they would have said: the billing
month for a 3DT invoice, the business line (41 or 49) for AX. A CSV invoice's period is then
checked against its End Utc dates (the end of the billed window). The delimiter is the first of
; tab , that makes the header row a known source. An .xlsx invoice whose sheet is not named after
a month is treated the same way.
"""

import calendar
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path

from app.imports.ax import AxFile, parse_ax
from app.imports.detect import How, recognise
from app.imports.errors import ImportFileError, Issue
from app.imports.invoice import InvoiceFile, parse_invoice, period_from_sheet_name
from app.imports.match import HEADER_ROWS, Match, names_on
from app.imports.profiles import AX, Profile
from app.imports.units import UnitListing, parse_unit_listing
from app.imports.workbook import CSV_DELIMITERS, Sheet, csv_sheet, read_csv, read_workbook

PERSON: How = "person"
Parsed = InvoiceFile | AxFile | UnitListing


def _month_sheet_name(period: str) -> str:
    year, month = (int(p) for p in period.split("-"))
    return f"{calendar.month_name[month]} {year}"


def _check_invoice_dates(invoice: InvoiceFile, file_name: str) -> None:
    """Most dated lines of such an invoice must end in its period. End Utc is the end of the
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


@dataclass(frozen=True)
class Reading:
    """A file, read, and how its columns were recognised."""

    parsed: Parsed
    profile: Profile
    how: How
    match_id: int | None = None
    names: Sequence[str] = ()  # the headings of the row that was used


@dataclass(frozen=True)
class Opened:
    """A file before its source is known. A CSV has one candidate per delimiter."""

    candidates: list[list[Sheet]]
    issues: list[Issue]

    def widest(self) -> list[Sheet]:
        """The reading with the most columns: the right delimiter splits a row the most."""

        def width(sheets: list[Sheet]) -> int:
            rows = (r for s in sheets for r in s.rows[:HEADER_ROWS])
            return max((sum(1 for c in r if c is not None) for r in rows), default=0)

        return max(self.candidates, key=width)

    def having(self, header_row: int, headings: Collection[str]) -> list[Sheet]:
        """The reading that has the headings on that row, else the widest."""
        for sheets in self.candidates:
            if set(headings) <= set(names_on(sheets, header_row)):
                return sheets
        return self.widest()


def is_csv(path: Path) -> bool:
    return path.suffix.lower() == ".csv"


def open_file(path: Path, *, limit: int | None = None) -> Opened:
    """limit: read at most that many rows of each sheet."""
    if not is_csv(path):
        return Opened([read_workbook(path, limit=limit)], [])
    text, issues = read_csv(path)
    return Opened([[csv_sheet(text, path.stem, d, limit=limit)] for d in CSV_DELIMITERS], issues)


def read_file(
    path: Path,
    *,
    period: str | None = None,
    ax_entity: str | None = None,
    match: Match | None = None,
    saved: Sequence[Match] = (),
    report_date: datetime | None = None,
) -> Reading:
    """match: a person's choice for this file, used as it is. saved: earlier choices, newest
    first, tried in the order of app.imports.detect. report_date: a unit listing's, Athens time."""
    opened = open_file(path)
    if match is not None:
        sheets = opened.having(match.header_row, match.columns.values())
        profile, how, match_id = match.profile(), PERSON, None
    else:
        found = recognise(opened.candidates, saved, file_name=path.name)
        sheets = opened.candidates[found.candidate]
        profile, how, match_id = found.profile, found.how, found.match_id
    parsed: Parsed
    match profile.source:
        case "invoice_3dt":
            parsed = _invoice(path, sheets, profile, period)
        case "ax":
            if is_csv(path):
                if ax_entity not in AX.sheet_labels:
                    known = ", ".join(AX.sheet_labels)
                    raise ImportFileError(
                        f"{path.name}: an AX CSV needs its business line chosen at upload "
                        f"({known})",
                        code="ax_entity_required",
                    )
                sheets = [Sheet(ax_entity, sheets[0].rows)]
            parsed = parse_ax(sheets, file_name=path.name, profile=profile)
        case "unit_listing":
            parsed = parse_unit_listing(
                sheets, file_name=path.name, profile=profile, report_date=report_date
            )
    parsed = replace(parsed, issues=[*opened.issues, *parsed.issues])
    return Reading(parsed, profile, how, match_id, names_on(sheets, profile.header_row))


def _invoice(path: Path, sheets: list[Sheet], profile: Profile, period: str | None) -> InvoiceFile:
    if is_csv(path):
        if period is None:
            raise ImportFileError(
                f"{path.name}: a CSV invoice needs the billing period chosen at upload",
                code="period_required",
            )
        sheets = [Sheet(_month_sheet_name(period), sheets[0].rows)]
    named = period_from_sheet_name(sheets[0].name) is not None
    invoice = parse_invoice(sheets, file_name=path.name, profile=profile, period=period)
    if is_csv(path) or not named:
        _check_invoice_dates(invoice, path.name)
    return invoice


def parse_file(path: Path, *, period: str | None = None, ax_entity: str | None = None) -> Parsed:
    return read_file(path, period=period, ax_entity=ax_entity).parsed
