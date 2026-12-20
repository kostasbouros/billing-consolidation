"""The billing period and the one definition of 'active in period' (plan section 2, step 2)."""

import calendar
import re
from dataclasses import dataclass
from datetime import date

# AX writes 1900-01-01 in Λήξη Υπηρεσίας for a line with no end.
NO_END = date(1900, 1, 1)
_PERIOD = re.compile(r"(\d{4})-(\d{2})")


@dataclass(frozen=True, order=True)
class Period:
    year: int
    month: int

    @classmethod
    def parse(cls, text: str) -> "Period":
        match = _PERIOD.fullmatch(text)
        if match is None or not 1 <= int(match[2]) <= 12:
            raise ValueError(f"period must be YYYY-MM, got {text!r}")
        return cls(int(match[1]), int(match[2]))

    @property
    def start(self) -> date:
        return date(self.year, self.month, 1)

    @property
    def end(self) -> date:
        return date(self.year, self.month, calendar.monthrange(self.year, self.month)[1])

    def __str__(self) -> str:
        return f"{self.year:04d}-{self.month:02d}"


def is_active_in(period: Period, service_start: date | None, service_end: date | None) -> bool:
    """Start blank or <= period end, and end blank, 1900-01-01 or >= period start."""
    started = service_start is None or service_start <= period.end
    not_ended = service_end is None or service_end == NO_END or service_end >= period.start
    return started and not_ended
