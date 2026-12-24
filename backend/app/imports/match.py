"""Matching a file's columns to a source's fields (ADR 0010). Pure: no database, no HTTP.

A person decides every match; this module suggests, checks and applies it. Columns on any
source's dropped list (euro amounts, personal data; ADR 0001) are never offered.
"""

import hashlib
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC
from difflib import SequenceMatcher
from typing import Literal

from app.imports.profiles import NOT_LOADED, PROFILES, Kind, Profile, Source
from app.imports.table import convert_cell, find, header_names, missing_required, normalise
from app.imports.workbook import Sheet

HEADER_ROWS = 15  # a heading row is looked for this far down
EXAMPLES = 3
SAMPLE = 200  # filled cells of a column that are tried as a date or a number
SIMILAR = 0.75

Sure = Literal["same", "saved", "check"]
BY_SOURCE: dict[Source, Profile] = {p.source: p for p in PROFILES}
_DROPPED = frozenset(normalise(d) for p in PROFILES for d in p.dropped)

# Other names a column goes by. Suggested only, always for a person to check.
ALIASES: dict[str, tuple[str, ...]] = {
    "imei": ("device id", "device", "identifier", "serial", "serial number"),
    "identifier": ("device id", "device", "imei", "serial", "serial number"),
    "serial": ("serial number", "serial no", "imei", "identifier", "device id"),
    "company": ("client", "customer", "customer name", "company name", "πελατης"),
    "billing_customer_name": ("πελατης", "επωνυμια", "επωνυμια πελατη", "customer name"),
    "billing_customer_code": ("κωδικος πελατη", "κωδ. πελατη", "customer code"),
    "unit_name": ("unit", "vehicle", "plate", "registration", "αριθμος οχηματος"),
    "vehicle_plate": ("πινακιδα", "οχημα", "plate", "vehicle", "unit name"),
    "status": ("unit status", "state", "κατασταση"),
    "product_info": ("product", "product name"),
    "service_name": ("service", "υπηρεσια"),
    "invoice": ("invoice no", "invoice number", "τιμολογιο"),
    "sim": ("sim card", "unit sim"),
    "unit_sim": ("sim card", "sim"),
    "last_data_received": ("last data", "last communication", "last seen"),
}


@dataclass(frozen=True)
class Match:
    """field -> the file's heading. A field left out is not loaded. id: the saved match's."""

    source: Source
    header_row: int
    columns: Mapping[str, str]
    id: int | None = None

    def profile(self) -> Profile:
        base = BY_SOURCE[self.source]
        columns = tuple(
            replace(c, chosen=self.columns.get(c.field, NOT_LOADED)) for c in base.columns
        )
        return replace(base, header_row=self.header_row, columns=columns)


class BadMatch(ValueError):
    """The match cannot be used; the message names headings and fields, never cell values."""


def is_dropped(name: str) -> bool:
    plain = normalise(name)
    head, _, tail = plain.rpartition(" (")  # header_names numbers repeats: 'Cost (2)'
    return plain in _DROPPED or (tail.rstrip(")").isdigit() and head in _DROPPED)


def offered(names: Sequence[str | None]) -> list[str]:
    return [n for n in names if n is not None and not is_dropped(n)]


def headings_key(names: Sequence[str | None]) -> str:
    """Stands for a set of headings, whatever their order; no heading can be read from it."""
    text = "\n".join(sorted(normalise(n) for n in names if n is not None))
    return hashlib.sha256(text.encode()).hexdigest()


def names_on(sheets: Sequence[Sheet], row: int) -> list[str]:
    """The headings on a row, over all sheets, each once."""
    seen: dict[str, None] = {}
    for sheet in sheets:
        if len(sheet.rows) >= row:
            seen.update((n, None) for n in header_names(sheet.rows[row - 1]) if n is not None)
    return list(seen)


def suggest(
    profile: Profile, names: Sequence[str], saved: Match | None
) -> dict[str, tuple[str, Sure]]:
    """field -> (heading, how sure). Each heading is used once, the surest use first."""
    free = offered(names)
    got: dict[str, tuple[str, Sure]] = {}

    def take(field: str, heading: str, sure: Sure) -> None:
        got[field] = (heading, sure)
        free.remove(heading)

    if saved is not None and saved.source == profile.source:
        for column in profile.columns:
            heading = saved.columns.get(column.field)
            if heading in free:
                take(column.field, heading, "saved")
    for column in profile.columns:
        same = None if column.field in got else find(column, free)
        if same is not None:
            take(column.field, same, "same")
    for column in profile.columns:
        if column.field in got:
            continue
        aliases = ALIASES.get(column.field, ())
        alias = next((n for a in aliases for n in free if normalise(n) == normalise(a)), None)
        if alias is not None:
            take(column.field, alias, "check")
    for column in profile.columns:
        if column.field in got or not free:
            continue
        wanted = normalise(column.header)
        near = max(free, key=lambda n: SequenceMatcher(None, normalise(n), wanted).ratio())
        if SequenceMatcher(None, normalise(near), wanted).ratio() >= SIMILAR:
            take(column.field, near, "check")
    return got


def best_header_row(sheets: Sequence[Sheet]) -> int:
    """The row that names the most known columns, else the first with the most words on it."""

    def score(row: int) -> tuple[int, int, int]:
        names = names_on(sheets, row)
        known = max(
            sum(1 for _, sure in suggest(p, names, None).values() if sure == "same")
            for p in PROFILES
        )
        words = sum(1 for n in names if any(c.isalpha() for c in n))
        return known, words, -row

    rows = min(HEADER_ROWS, max((len(s.rows) for s in sheets), default=1))
    return max(range(1, max(rows, 1) + 1), key=score)


def best_source(suggested: Mapping[Source, Mapping[str, tuple[str, Sure]]]) -> Source:
    """The source with the largest share of its required columns filled in, sure ones first."""

    def score(source: Source) -> tuple[float, float]:
        required = [c.field for c in BY_SOURCE[source].columns if c.required]
        got = suggested[source]
        sure = sum(1 for f in required if f in got and got[f][1] != "check")
        return sure / len(required), sum(1 for f in required if f in got) / len(required)

    return max(suggested, key=score)


@dataclass(frozen=True)
class FileColumn:
    name: str
    filled: int
    examples: list[str]
    # kind of field -> why the values do not look like it: empty, mostly_empty, repeated,
    # not_dates, not_elapsed, not_numbers.
    warnings: dict[Kind, str]


_KINDS: dict[Kind, str] = {
    "date": "not_dates",
    "datetime_utc": "not_dates",
    "datetime_local": "not_dates",
    "elapsed_days": "not_elapsed",
    "number": "not_numbers",
}


def _warnings(values: Sequence[object], rows: int) -> dict[Kind, str]:
    if not values:
        return dict.fromkeys(("text", "key", *_KINDS), "empty")
    found: dict[Kind, str] = {}
    if len(values) * 2 < rows:
        found["key"] = "mostly_empty"
    elif len({str(v).strip() for v in values}) * 5 < len(values):
        # A device may be on a few lines, one per service; a company is on hundreds.
        found["key"] = "repeated"
    sample = values[:SAMPLE]
    for kind, code in _KINDS.items():
        if sum(1 for v in sample if convert_cell(kind, v, UTC)[1] is None) * 2 < len(sample):
            found[kind] = code
    return found


def inspect(sheets: Sequence[Sheet], header_row: int) -> list[FileColumn]:
    """Every column that may be chosen: how many rows are filled, examples, and what it is not."""
    cells: dict[str, list[object]] = {n: [] for n in offered(names_on(sheets, header_row))}
    rows = 0
    for sheet in sheets:
        if len(sheet.rows) < header_row:
            continue
        at = [
            (i, cells[n])
            for i, n in enumerate(header_names(sheet.rows[header_row - 1]))
            if n in cells
        ]
        for row in sheet.rows[header_row:]:
            if all(c is None or (isinstance(c, str) and not c.strip()) for c in row):
                continue
            rows += 1
            for i, values in at:
                value = row[i] if i < len(row) else None
                if value is not None and str(value).strip():
                    values.append(value)
    result = []
    for name, values in cells.items():
        shown: dict[str, None] = {}
        for value in values:
            shown[str(convert_cell("text", value, None)[0])[:40]] = None
            if len(shown) == EXAMPLES:
                break
        result.append(FileColumn(name, len(values), list(shown), _warnings(values, rows)))
    return result


def check_match(profile: Profile, columns: Mapping[str, str], names: Collection[str]) -> None:
    """Refuse a match that cannot be loaded; a doubtful one is only warned about on the page."""
    known = {c.field for c in profile.columns}
    for field, heading in columns.items():
        if field not in known:
            raise BadMatch(f"'{field}' is not a column of this kind of file")
        if heading not in names or is_dropped(heading):
            raise BadMatch(f"Column '{heading}' can't be chosen")
    twice = [h for h in columns.values() if list(columns.values()).count(h) > 1]
    if twice:
        raise BadMatch(f"Column '{twice[0]}' is chosen more than once")
    missing = missing_required(profile, columns.keys())
    if missing:
        raise BadMatch(f"Choose a column for: {', '.join(missing)}")


_INVOICE_WORDS = ("τιμολογ", "παραστατικ")
_AMOUNT_WORDS = ("αξια", "ποσο", "συνολο", "φπα", "υπολοιπο", "πληρωτεο")
_DEVICE_WORDS = ("serial", "imei", "identifier", "συσκευ", "device", "οχημα", "συμφωνι")


def is_customer_invoices(names: Sequence[str]) -> bool:
    """A list of customer invoices: an invoice, a customer and an amount, and nothing that could
    name a device or an agreement. No match can make it usable."""
    plain = [normalise(n) for n in names]

    def has(words: Sequence[str]) -> bool:
        return any(w in n for n in plain for w in words)

    return has(_INVOICE_WORDS) and has(_AMOUNT_WORDS) and has(("πελατ",)) and not has(_DEVICE_WORDS)
