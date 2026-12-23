"""Settings catalogue (phase-5 spec): each key has a type and a range; a value outside it is
refused. Defaults and ranges are written here by hand."""

import pytest

from app.settings_catalog import CATALOGUE, InvalidSetting, validate

DEFAULTS = {
    "silent_unit_days": 90,
    "upload_max_mb": 50,
    "overdue_grace_days": 0,
    "match_pct_alert": 0,
    "lockout_max_email_failures": 5,
    "lockout_max_ip_failures": 20,
    "lockout_window_minutes": 15,
    "session_ttl_minutes": 480,
    "retention_months": 24,
}


def test_the_catalogue_has_exactly_these_keys_and_defaults() -> None:
    assert {k: s.default for k, s in CATALOGUE.items()} == DEFAULTS


@pytest.mark.parametrize(
    ("key", "low", "high"),
    [
        ("silent_unit_days", 1, 36500),
        ("upload_max_mb", 1, 500),
        ("overdue_grace_days", 0, 365),
        ("lockout_max_email_failures", 3, 20),
        ("lockout_max_ip_failures", 5, 200),
        ("lockout_window_minutes", 5, 1440),
        ("session_ttl_minutes", 15, 1440),
    ],
)
def test_whole_number_settings_accept_their_range_and_nothing_else(
    key: str, low: int, high: int
) -> None:
    assert validate(key, low) == low
    assert validate(key, high) == high
    for bad in (low - 1, high + 1, 1.5, "10", True, None):
        with pytest.raises(InvalidSetting):
            validate(key, bad)


def test_the_match_alert_is_a_percentage_with_two_decimals() -> None:
    assert validate("match_pct_alert", 0) == 0
    assert validate("match_pct_alert", 100) == 100
    assert validate("match_pct_alert", 62.13) == 62.13
    for bad in (-0.01, 100.01, 62.135, "62", True, None):
        with pytest.raises(InvalidSetting):
            validate("match_pct_alert", bad)


def test_an_unknown_key_is_a_key_error() -> None:
    with pytest.raises(KeyError):
        validate("no_such_setting", 1)
