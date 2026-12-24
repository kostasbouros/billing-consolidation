"""Shared by the three parsers: header check and cell conversion, driven by a Profile."""

import re
import unicodedata
from collections import Counter
from collections.abc import Collection, Iterable, Sequence
from datetime import UTC, date, datetime, tzinfo
from typing import Any

from app.imports.errors import Issue, MissingColumnsError
from app.imports.keys import key_text
from app.imports.profiles import NOT_LOADED, Column, Kind, Profile
from app.imports.workbook import Sheet

DATE_FORMATS = ("%d/%m/%Y", "%Y-%m-%d", "%d.%m.%Y")
DATETIME_FORMATS = (
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y %H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M",
    *DATE_FORMATS,
)
ELAPSED = re.compile(r"^(\d+)\s+(day|hour|minute|second)s?\s+ago$", re.IGNORECASE)


def header_names(cells: Sequence[object]) -> list[str | None]:
    """Trim header cells; number repeated names in order: 'Περιγραφή (1)', 'Περιγραφή (2)'."""
    names = [str(c).strip() if c is not None and str(c).strip() else None for c in cells]
    counts = Counter(n for n in names if n is not None)
    seen: Counter[str] = Counter()
    result: list[str | None] = []
    for name in names:
        if name is not None and counts[name] > 1:
            seen[name] += 1
            name = f"{name} ({seen[name]})"
        result.append(name)
    return result


def normalise(heading: str) -> str:
    """A heading without case, accents or extra spaces."""
    plain = unicodedata.normalize("NFD", " ".join(heading.split()).casefold())
    return "".join(c for c in plain if not unicodedata.combining(c))


def find(column: Column, names: Collection[str], *, similar: bool = True) -> str | None:
    """The heading that holds the column: the chosen one, its own name, or the only one that
    differs just by case, accents or spaces."""
    if column.chosen == NOT_LOADED:
        return None
    if column.heading in names:
        return column.heading
    if column.header in names:  # an AX sheet that does not have the chosen heading
        return column.header
    wanted = normalise(column.header)
    alike = [n for n in names if normalise(n) == wanted] if similar else []
    return alike[0] if len(alike) == 1 else None


def missing_required(profile: Profile, found: Collection[str]) -> list[str]:
    """Headers a file must have and does not, given the fields it was found to hold."""
    missing = [c.header for c in profile.columns if c.required and c.field not in found]
    header = {c.field: c.header for c in profile.columns}
    for group in profile.either:
        if not any(f in found for f in group):
            missing.append(" / ".join(header[f] for f in group))
    return missing


def check_header(
    profile: Profile, names: Sequence[str | None], *, file_name: str, sheet: str
) -> tuple[dict[str, int], list[Issue]]:
    """Return header -> column position for the columns found, plus a warning for each optional
    column that is missing and each column that is not known."""
    position = {n: i for i, n in enumerate(names) if n is not None}
    found_at = {c.field: find(c, position) for c in profile.columns}
    missing = missing_required(profile, {f for f, h in found_at.items() if h is not None})
    if missing:
        found = [n for n in names if n is not None]
        raise MissingColumnsError(file_name, sheet, profile.header_row, missing, found)
    issues = [
        Issue(
            "column_missing",
            "warning",
            f"Column '{c.header}' was not found; it is left blank",
            sheet=sheet,
            row=profile.header_row,
            column=c.header,
        )
        for c in profile.columns
        if found_at[c.field] is None
    ]
    known = {h for h in found_at.values() if h is not None}
    known |= {c.header for c in profile.columns} | profile.dropped
    issues += [
        Issue(
            "unknown_column",
            "warning",
            f"Column '{n}' is not in the {profile.source} profile and was not imported",
            sheet=sheet,
            row=profile.header_row,
            column=n,
        )
        for n in names
        if n is not None and n not in known
    ]
    index = {c.header: found_at[c.field] for c in profile.columns}
    return {c: position[h] for c, h in index.items() if h is not None}, issues


def _parse_datetime(text: str, formats: Sequence[str]) -> datetime | None:
    for fmt in formats:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _text(value: object) -> str | None:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, datetime | date):
        return value.isoformat()
    text = str(value).strip()
    return text or None


def _number(value: object) -> tuple[Any, str | None]:
    if isinstance(value, bool):
        return None, "not_a_number"
    if isinstance(value, int | float):
        return value, None
    try:
        return float(str(value).strip().rstrip("%").strip().replace(",", ".")), None
    except ValueError:
        return None, "not_a_number"


def _date(value: object) -> tuple[Any, str | None]:
    if isinstance(value, datetime):
        return value.date(), None
    if isinstance(value, date):
        return value, None
    if isinstance(value, str):
        parsed = _parse_datetime(value.strip(), DATETIME_FORMATS)
        if parsed is not None:
            return parsed.date(), None
    return None, "not_a_date"


def _datetime(value: object, tz: tzinfo) -> tuple[Any, str | None]:
    parsed: datetime | None = None
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        parsed = datetime(value.year, value.month, value.day)
    elif isinstance(value, str):
        parsed = _parse_datetime(value.strip(), DATETIME_FORMATS)
    if parsed is None:
        return None, "not_a_date"
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=tz)
    return parsed.astimezone(UTC), None


def _elapsed_days(value: object) -> tuple[Any, str | None]:
    match = ELAPSED.match(str(value).strip())
    if match is None:
        return None, "not_elapsed_time"
    amount, unit = int(match.group(1)), match.group(2).lower()
    return (amount if unit == "day" else 0), None


def convert_cell(kind: Kind, value: object, tz: tzinfo | None) -> tuple[Any, str | None]:
    """Return (value, issue_code). Blank cells are (None, None) for every kind."""
    if kind == "key":
        return key_text(value)
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, None
    match kind:
        case "text":
            return _text(value), None
        case "number":
            return _number(value)
        case "date":
            return _date(value)
        case "datetime_utc":
            return _datetime(value, UTC)
        case "datetime_local":
            if tz is None:
                raise ValueError("datetime_local needs the file's time zone")
            return _datetime(value, tz)
        case "elapsed_days":
            return _elapsed_days(value)


ISSUE_TEXT = {
    "key_scientific_notation": "stored as a number in scientific notation; digits may be lost",
    "key_fractional": "a key column holds a fractional number",
    "key_unexpected_type": "a key column holds a value that is not text or a whole number",
    "not_a_number": "not a number",
    "not_a_date": "not a date in a known format",
    "not_elapsed_time": "not an elapsed time like '595 days ago'",
}


def read_rows(
    profile: Profile,
    index: dict[str, int],
    rows: Iterable[Sequence[object]],
    *,
    first_row: int,
    sheet: str,
    tz: tzinfo | None,
) -> tuple[list[tuple[int, dict[str, Any]]], list[Issue]]:
    """Convert data rows to {field: value}, keyed by their Excel row number. Empty rows skip."""
    parsed: list[tuple[int, dict[str, Any]]] = []
    issues: list[Issue] = []
    for row_no, cells in enumerate(rows, start=first_row):
        if all(c is None or (isinstance(c, str) and not c.strip()) for c in cells):
            continue
        values: dict[str, Any] = {}
        for column in profile.columns:
            pos = index.get(column.header)
            raw = cells[pos] if pos is not None and pos < len(cells) else None
            values[column.field], code = convert_cell(column.kind, raw, tz)
            if code is not None:
                issues.append(
                    Issue(
                        code,
                        "warning",
                        f"{column.heading}: {ISSUE_TEXT[code]}",
                        sheet=sheet,
                        row=row_no,
                        column=column.heading,
                    )
                )
        parsed.append((row_no, values))
    return parsed, issues


def read_sheet(
    profile: Profile, sheet: Sheet, *, file_name: str, tz: tzinfo | None = None
) -> tuple[list[tuple[int, dict[str, Any]]], list[Issue]]:
    """Check the header row of one sheet, then convert the rows below it."""
    header = sheet.rows[profile.header_row - 1] if len(sheet.rows) >= profile.header_row else ()
    index, issues = check_header(
        profile, header_names(header), file_name=file_name, sheet=sheet.name
    )
    parsed, row_issues = read_rows(
        profile,
        index,
        sheet.rows[profile.header_row :],
        first_row=profile.header_row + 1,
        sheet=sheet.name,
        tz=tz,
    )
    return parsed, issues + row_issues
