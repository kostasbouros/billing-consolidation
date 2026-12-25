"""Which months and years a widget over time shows, and what each is compared with (ADR 0014).
Pure: the caller says which months are loaded."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from typing import Literal

Change = Literal["previous", "year_before"]


@dataclass(frozen=True, slots=True)
class Column:
    period: date | None  # the month with its figures; None: a year with no month loaded
    year: int | None  # set for a year, which is its last loaded month
    base: date | None  # the loaded month it is compared with


def back(period: date, months: int) -> date:
    year, month = divmod(period.year * 12 + period.month - 1 - months, 12)
    return date(year, month + 1, 1)


def earliest(last: date, months: int | None, years: int | None, change: Change | None) -> date:
    """The first month that columns() can need."""
    reach = {None: 0, "previous": 1, "year_before": 12}[change]
    first = back(last, (months or 1) - 1 + reach)
    return min(first, date(last.year - years, 1, 1)) if years else first


def columns(
    last: date,
    loaded: Collection[date],
    months: int | None,
    years: int | None,
    change: Change | None,
) -> list[Column]:
    """The last `months` months, then the last `years` years, oldest first; with neither, the month
    `last` alone. Those before the first with figures are left out. One in between without figures
    keeps its place, and nothing is compared with it."""
    known = sorted(p for p in loaded if p <= last)
    out = []

    shown = [back(last, k) for k in reversed(range(months or (0 if years else 1)))]
    first = next((p for p in shown if p in known), last)
    for p in shown:
        if p >= first:
            base = back(p, 1 if change == "previous" else 12)
            compared = change is not None and p in known and base in known
            out.append(Column(p, None, base if compared else None))

    newest = {p.year: p for p in known}  # sorted, so a year keeps its last month
    span = range(last.year - (years or 0) + 1, last.year + 1)
    first_year = next((y for y in span if y in newest), last.year)
    for y in span:
        if y >= first_year:
            base_of = newest.get(y - 1) if change is not None and y in newest else None
            out.append(Column(newest.get(y), y, base_of))
    return out
