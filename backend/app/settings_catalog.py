"""The settings an Administrator may change (phase-5 spec): key, default, type and range.

The seed writes the defaults; PATCH /settings/{key} checks a new value here. Pure: no database.
overdue_grace_days and match_pct_alert are stored for later phases; nothing reads them yet, and
their defaults (0) change no behaviour until the owner sets them.
"""

from dataclasses import dataclass
from decimal import Decimal


class InvalidSetting(ValueError):
    """The value has the wrong type or is out of range; the message says which."""


@dataclass(frozen=True, slots=True)
class SettingSpec:
    default: int | float
    minimum: int | float
    maximum: int | float
    description: str
    decimals: int = 0  # 0 = whole numbers only


def _whole(default: int, minimum: int, maximum: int, description: str) -> SettingSpec:
    return SettingSpec(default, minimum, maximum, description)


CATALOGUE: dict[str, SettingSpec] = {
    "silent_unit_days": _whole(
        90, 1, 36500, "A unit with no data for more than this many days is silent"
    ),
    "upload_max_mb": _whole(50, 1, 500, "Largest file accepted by an upload, in MB"),
    "overdue_grace_days": _whole(0, 0, 365, "Days of grace before a case counts as overdue"),
    "match_pct_alert": SettingSpec(
        0, 0, 100, "Alert when a month's match % falls below this; 0 = no alert", decimals=2
    ),
    "lockout_max_email_failures": _whole(
        5, 3, 20, "Failed sign-ins for one e-mail within the window that lock it"
    ),
    "lockout_max_ip_failures": _whole(
        20, 5, 200, "Failed sign-ins from one address within the window that refuse it"
    ),
    "lockout_window_minutes": _whole(
        15, 5, 1440, "Minutes the sign-in failures are counted over, and a lock lasts"
    ),
    "retention_months": _whole(
        24, 13, 120, "Months that files and rows naming people are kept (plan section 8)"
    ),
    "session_ttl_minutes": _whole(
        480, 15, 1440, "Minutes a session lasts without a refresh (never past 24 hours)"
    ),
}


def validate(key: str, value: object) -> int | float:
    """The value, if it suits the key; InvalidSetting otherwise. An unknown key is a KeyError."""
    spec = CATALOGUE[key]
    # bool is an int in Python, but true is not a number of days.
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise InvalidSetting(f"{key} must be a number")
    if spec.decimals == 0 and not isinstance(value, int):
        raise InvalidSetting(f"{key} must be a whole number")
    if spec.decimals and Decimal(str(value)).as_tuple().exponent < -spec.decimals:  # type: ignore[operator]
        raise InvalidSetting(f"{key} has at most {spec.decimals} decimals")
    if not spec.minimum <= value <= spec.maximum:
        raise InvalidSetting(f"{key} must be from {spec.minimum} to {spec.maximum}")
    return value
