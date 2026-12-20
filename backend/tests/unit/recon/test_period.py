from datetime import date

import pytest

from app.recon.period import Period, is_active_in

NOV = Period.parse("2026-11")
NO_END = date(1900, 1, 1)


def test_period_parse_gives_first_and_last_day() -> None:
    assert NOV.start == date(2026, 11, 1)
    assert NOV.end == date(2026, 11, 30)
    assert Period.parse("2026-12").end == date(2026, 12, 31)
    assert Period.parse("2028-02").end == date(2028, 2, 29)


@pytest.mark.parametrize("text", ["2026-13", "2026-1", "26-11", "", "2026-11-01"])
def test_period_parse_refuses_malformed_text(text: str) -> None:
    with pytest.raises(ValueError):
        Period.parse(text)


@pytest.mark.parametrize(
    ("start", "end", "active"),
    [
        (None, NO_END, True),
        (None, None, True),
        (date(2026, 11, 30), NO_END, True),  # starts on the period end
        (date(2026, 12, 1), NO_END, False),  # starts the day after
        (None, date(2026, 11, 1), True),  # ends on the period start
        (None, date(2026, 10, 31), False),  # ends the day before
        (date(2026, 1, 1), date(2027, 1, 1), True),
    ],
)
def test_is_active_in_period_boundaries(start: date | None, end: date | None, active: bool) -> None:
    assert is_active_in(NOV, start, end) is active
