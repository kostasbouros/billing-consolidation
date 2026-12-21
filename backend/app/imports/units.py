"""Unit listing: what is live on the 3DTracking platform, one row per unit.

Rows 1 to 3 hold a title with the snapshot time and the time zone; the header is row 4.
Local times are converted to UTC with that zone.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone

from app.imports.errors import ImportFileError, Issue
from app.imports.keys import device_key
from app.imports.profiles import UNIT_LISTING
from app.imports.table import read_sheet
from app.imports.workbook import Sheet

SNAPSHOT = re.compile(r"as at (\d{1,2}/\d{1,2}/\d{4} \d{1,2}:\d{2})")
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


def _preamble(sheet: Sheet, file_name: str) -> tuple[datetime, timezone]:
    text = " ".join(
        str(c) for row in sheet.rows[: UNIT_LISTING.header_row - 1] for c in row if c is not None
    )
    snapshot, zone = SNAPSHOT.search(text), ZONE.search(text)
    if snapshot is None or zone is None:
        raise ImportFileError(
            f"{file_name}: rows 1 to {UNIT_LISTING.header_row - 1} must give the snapshot time "
            "('as at dd/mm/yyyy hh:mm') and the time zone ('GMT+02:00')",
            code="snapshot_missing",
        )
    sign = 1 if zone.group(1) == "+" else -1
    tz = timezone(sign * timedelta(hours=int(zone.group(2)), minutes=int(zone.group(3))))
    local = datetime.strptime(snapshot.group(1), "%d/%m/%Y %H:%M").replace(tzinfo=tz)
    return local.astimezone(UTC), tz


def parse_unit_listing(sheets: Sequence[Sheet], *, file_name: str) -> UnitListing:
    sheet = sheets[0]
    snapshot_at, tz = _preamble(sheet, file_name)
    parsed, issues = read_sheet(UNIT_LISTING, sheet, file_name=file_name, tz=tz)
    units = [Unit(source_row=row, **values) for row, values in parsed]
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
