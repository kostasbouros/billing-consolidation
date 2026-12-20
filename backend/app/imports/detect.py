"""Say which source a workbook is from its header signature, never from its file name."""

from collections.abc import Sequence

from app.imports.errors import UnknownSourceError
from app.imports.profiles import PROFILES, Profile
from app.imports.table import header_names
from app.imports.workbook import Sheet

MAX_HEADER_ROW = max(p.header_row for p in PROFILES)


def _names(sheet: Sheet, row: int) -> set[str]:
    if len(sheet.rows) < row:
        return set()
    return {n for n in header_names(sheet.rows[row - 1]) if n is not None}


def detect(sheets: Sequence[Sheet], *, file_name: str) -> Profile:
    for profile in PROFILES:
        if any(profile.signature <= _names(s, profile.header_row) for s in sheets):
            return profile
    found: dict[str, list[str]] = {}
    for sheet in sheets:
        for row in sheet.rows[:MAX_HEADER_ROW]:
            names = [n for n in header_names(row) if n is not None]
            if names:
                found[sheet.name] = names
                break
    raise UnknownSourceError(file_name, found)
