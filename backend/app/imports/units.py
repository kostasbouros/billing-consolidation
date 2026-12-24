"""Unit listing: what is live on the 3DTracking platform, one row per unit.

Rows 1 to 3 hold a title with the snapshot time and the time zone; the header is row 4.
Local times are converted to UTC with that zone. A file without them needs the report date from
a person, who gives it in Athens time (ADR 0010).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta, timezone

from app.imports.errors import ImportFileError, Issue
from app.imports.invoice import MONTHS
from app.imports.keys import device_key
from app.imports.profiles import UNIT_LISTING, Profile
from app.imports.table import read_sheet
from app.imports.workbook import Sheet

# "as at 26/11/2026 11:02" or "as at 01 Oct 2026 01:17".
SNAPSHOT = re.compile(
    r"as at (\d{1,2})(?:/(\d{1,2})/| ([a-z]{3,9}) )(\d{4}) (\d{1,2}):(\d{2})", re.IGNORECASE
)
ZONE = re.compile(r"GMT\s*([+-])(\d{1,2}):?(\d{2})")


@dataclass(frozen=True)
class Unit:
    source_row: int
    company: str | None
    unit_name: str | None
    unit_group: str | None
    identifier: str | None
    last_data_received: datetime | None
    unit_sim: str | None
    last_data_elapsed_days: int | None
    tags: str | None
    product_type: str | None
    make: str | None
    product_info: str | None
    status: str | None
    created_date: datetime | None
    unit_model: str | None
    date_allocated: datetime | None


@dataclass(frozen=True)
class UnitListing:
    snapshot_at: datetime  # UTC
    units: list[Unit]
    issues: list[Issue]


def _last_sunday(year: int, month: int) -> date:
    day = date(year, month, 31)  # March and October both have 31 days
    return day - timedelta(days=(day.weekday() + 1) % 7)


def athens(local: datetime) -> timezone:
    """Greece's offset at a local time: UTC+3 from the last Sunday of March to the last Sunday of
    October, else UTC+2. By rule, because a Windows machine has no time zone database."""
    starts = datetime.combine(_last_sunday(local.year, 3), datetime.min.time()).replace(hour=3)
    ends = datetime.combine(_last_sunday(local.year, 10), datetime.min.time()).replace(hour=4)
    return timezone(timedelta(hours=3 if starts <= local < ends else 2))


def _title(sheet: Sheet, header_row: int) -> str:
    return " ".join(str(c) for row in sheet.rows[: header_row - 1] for c in row if c is not None)


def _written_at(title: str) -> datetime | None:
    found = SNAPSHOT.search(title)
    if found is None:
        return None
    day, number, name, year, hour, minute = found.groups()
    month = (
        int(number)
        if number
        else next((n for m, n in MONTHS.items() if m.startswith(name.lower())), 0)
    )
    try:
        return datetime(int(year), month, int(day), int(hour), int(minute))
    except ValueError:
        return None


def _zone(title: str) -> timezone | None:
    found = ZONE.search(title)
    if found is None:
        return None
    sign = 1 if found.group(1) == "+" else -1
    return timezone(sign * timedelta(hours=int(found.group(2)), minutes=int(found.group(3))))


def needs_report_date(sheet: Sheet, header_row: int) -> bool:
    """The rows above the headings do not say when the report was made, and in which zone."""
    title = _title(sheet, header_row)
    return _written_at(title) is None or _zone(title) is None


def _report_time(
    sheet: Sheet, header_row: int, file_name: str, given: datetime | None
) -> tuple[datetime, timezone]:
    """When the report was made (UTC), and the zone of the file's own times."""
    title = _title(sheet, header_row)
    written, zone = _written_at(title), _zone(title)
    if written is not None and zone is not None:
        return written.replace(tzinfo=zone).astimezone(UTC), zone
    if given is None:
        raise ImportFileError(
            f"{file_name}: the rows above the headings must give the report's date "
            "('as at dd/mm/yyyy hh:mm') and its time zone ('GMT+02:00')",
            code="snapshot_missing",
        )
    return given.replace(tzinfo=athens(given)).astimezone(UTC), zone or athens(given)


def _with_days(unit: Unit, snapshot_at: datetime) -> Unit:
    """Days since the last data, worked out when the file leaves them blank."""
    if unit.last_data_elapsed_days is not None or unit.last_data_received is None:
        return unit
    days = max(0, (snapshot_at - unit.last_data_received).days)
    return replace(unit, last_data_elapsed_days=days)


def parse_unit_listing(
    sheets: Sequence[Sheet],
    *,
    file_name: str,
    profile: Profile = UNIT_LISTING,
    report_date: datetime | None = None,
) -> UnitListing:
    """report_date: given by a person in Athens time, used only when the file has none."""
    sheet = sheets[0]
    snapshot_at, tz = _report_time(sheet, profile.header_row, file_name, report_date)
    parsed, issues = read_sheet(profile, sheet, file_name=file_name, tz=tz)
    units = [_with_days(Unit(source_row=row, **values), snapshot_at) for row, values in parsed]
    first_row: dict[str, int] = {}
    for unit in units:
        if unit.identifier is None:
            continue
        key = device_key(unit.identifier)
        if key in first_row:
            issues.append(
                Issue(
                    "unit_duplicate_identifier",
                    "info",
                    f"Same Identifier as row {first_row[key]}; both rows are kept",
                    sheet=sheet.name,
                    row=unit.source_row,
                )
            )
        else:
            first_row[key] = unit.source_row
    return UnitListing(snapshot_at, units, issues)
