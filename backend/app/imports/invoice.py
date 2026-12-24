"""3DTracking invoice: what 3DTracking charges us, one row per device per service."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from app.imports.errors import ImportFileError, Issue
from app.imports.profiles import INVOICE_3DT, Profile
from app.imports.table import read_sheet
from app.imports.workbook import Sheet

MONTHS = {
    m: i
    for i, m in enumerate(
        (
            "january", "february", "march", "april", "may", "june",
            "july", "august", "september", "october", "november", "december",
        ),
        start=1,
    )
}  # fmt: skip


@dataclass(frozen=True)
class InvoiceLine:
    source_row: int
    invoice: str | None
    unit_name: str | None
    imei: str | None
    company: str | None
    service_name: str | None
    hours_month: float | None
    active_hours: float | None
    active_time_pct: float | None
    start_utc: datetime | None
    end_utc: datetime | None


@dataclass(frozen=True)
class InvoiceFile:
    period: str  # YYYY-MM, from the sheet name
    lines: list[InvoiceLine]
    issues: list[Issue]


def period_from_sheet_name(name: str) -> str | None:
    """'November 2026' -> '2026-11'. English month names, as 3DTracking writes them."""
    parts = name.split()
    if len(parts) != 2 or parts[0].lower() not in MONTHS or not parts[1].isdigit():
        return None
    return f"{int(parts[1]):04d}-{MONTHS[parts[0].lower()]:02d}"


def parse_invoice(
    sheets: Sequence[Sheet],
    *,
    file_name: str,
    profile: Profile = INVOICE_3DT,
    period: str | None = None,
) -> InvoiceFile:
    """period: the month chosen at upload, used when the sheet is not named after one."""
    sheet = sheets[0]
    named = period_from_sheet_name(sheet.name)
    period = named or period
    if period is None:
        raise ImportFileError(
            f"{file_name}: sheet '{sheet.name}' is not a billing month like 'November 2026'",
            code="invoice_period_unreadable",
        )
    parsed, issues = read_sheet(profile, sheet, file_name=file_name)
    if named is None:
        issues.insert(
            0,
            Issue(
                "invoice_period_from_upload",
                "warning",
                f"Sheet '{sheet.name}' is not named after a month like 'November 2026'; "
                f"the month chosen at upload, {period}, was used",
                sheet=sheet.name,
            ),
        )
    issues += [
        Issue(
            "extra_sheet",
            "warning",
            f"Sheet '{s.name}' was not imported: a 3DT invoice has one sheet",
            sheet=s.name,
        )
        for s in sheets[1:]
    ]
    lines = [InvoiceLine(source_row=row, **values) for row, values in parsed]
    return InvoiceFile(period, lines, issues)
