"""Say which source a file is, and on which row its headings are, from the headings and never
from the file name (ADR 0010). In this order, and only if exactly one source fits:

1. every column by its exact name;
2. every column, ignoring case, accents and extra spaces;
3. a match a person saved, the newest whose headings are all there;
4. every required column, as in 1 and 2: the optional ones missing load as blank.

Otherwise a person matches the columns: nothing is loaded on a guess.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal

from app.imports.errors import ImportFileError, MissingColumnsError, UnknownSourceError
from app.imports.match import HEADER_ROWS, Match, is_customer_invoices, names_on
from app.imports.profiles import PROFILES, Profile
from app.imports.table import find, header_names, missing_required
from app.imports.workbook import Sheet

How = Literal["exact", "similar", "saved", "person"]


@dataclass(frozen=True)
class Found:
    profile: Profile
    how: How
    candidate: int = 0  # which way of splitting a CSV
    match_id: int | None = None


def _rows(first: int) -> list[int]:
    """The usual heading row first, then the others from the top."""
    return [first, *(r for r in range(1, HEADER_ROWS + 1) if r != first)]


def _headings(sheets: Sequence[Sheet], profile: Profile, row: int) -> list[list[str]]:
    """The headings of each sheet the source reads, on that row."""
    read = sheets if profile.all_sheets else sheets[:1]
    return [[n for n in header_names(s.rows[row - 1]) if n] for s in read if len(s.rows) >= row]


def _fits(profile: Profile, names: Sequence[str], *, similar: bool, every: bool) -> bool:
    found = {c.field for c in profile.columns if find(c, names, similar=similar) is not None}
    if every and len(found) < len(profile.columns):
        return False
    return not missing_required(profile, found)


def _by_name(
    candidates: Sequence[Sequence[Sheet]], *, similar: bool, every: bool
) -> tuple[Profile, int] | None:
    fitting: dict[str, tuple[Profile, int]] = {}
    for at, sheets in enumerate(candidates):
        for profile in PROFILES:
            if profile.source in fitting:
                continue
            for row in _rows(profile.header_row):
                if any(
                    _fits(profile, names, similar=similar, every=every)
                    for names in _headings(sheets, profile, row)
                ):
                    fitting[profile.source] = replace(profile, header_row=row), at
                    break
    return next(iter(fitting.values())) if len(fitting) == 1 else None


def _by_saved(candidates: Sequence[Sequence[Sheet]], saved: Sequence[Match]) -> Found | None:
    for match in saved:
        wanted = set(match.columns.values())
        profile = match.profile()
        for at, sheets in enumerate(candidates):
            for row in _rows(match.header_row):
                names = {n for sheet in _headings(sheets, profile, row) for n in sheet}
                if wanted <= names:
                    return Found(replace(profile, header_row=row), "saved", at, match.id)
    return None


def recognise(
    candidates: Sequence[Sequence[Sheet]], saved: Sequence[Match] = (), *, file_name: str
) -> Found:
    """candidates: the file's sheets; for a CSV, one reading per delimiter."""
    steps: tuple[tuple[How, bool], ...] = (("exact", False), ("similar", True))
    for how, similar in steps:
        named = _by_name(candidates, similar=similar, every=True)
        if named is not None:
            return Found(named[0], how, named[1])
    by_saved = _by_saved(candidates, saved)
    if by_saved is not None:
        return by_saved
    for how, similar in steps:
        named = _by_name(candidates, similar=similar, every=False)
        if named is not None:
            return Found(named[0], how, named[1])
    raise _refusal(candidates, file_name)


def _refusal(candidates: Sequence[Sequence[Sheet]], file_name: str) -> ImportFileError:
    for sheets in candidates:
        for row in range(1, HEADER_ROWS + 1):
            if is_customer_invoices(names_on(sheets, row)):
                return ImportFileError(
                    f"{file_name}: this is a list of customer invoices. It has no device column, "
                    "so it can't be used here. Export the AX agreements instead and send that file",
                    code="customer_invoices",
                )
    for sheets in candidates:
        for profile in PROFILES:
            for there in _headings(sheets, profile, profile.header_row):
                if profile.signature <= set(there):
                    found = {c.field for c in profile.columns if find(c, there) is not None}
                    missing = missing_required(profile, found)
                    return MissingColumnsError(
                        file_name, sheets[0].name, profile.header_row, missing, there
                    )
    seen: dict[str, Sequence[str]] = {}
    for sheet in candidates[0]:
        first = (header_names(r) for r in sheet.rows[:HEADER_ROWS])
        shown = next((kept for r in first if (kept := [n for n in r if n])), [])
        if shown:
            seen[sheet.name] = shown
    return UnknownSourceError(file_name, seen)


def detect(sheets: Sequence[Sheet], *, file_name: str) -> Profile:
    return recognise([sheets], file_name=file_name).profile
