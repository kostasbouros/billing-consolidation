import json

import pytest

from app.imports.profiles import PROFILES, Profile, profile_from_json, profile_to_json


@pytest.mark.parametrize("profile", PROFILES, ids=lambda p: p.source)
def test_a_profile_survives_a_trip_through_json(profile: Profile) -> None:
    stored = json.loads(json.dumps(profile_to_json(profile), ensure_ascii=False))
    assert profile_from_json(profile.source, stored) == profile


def test_the_json_is_readable_by_a_person() -> None:
    ax = next(p for p in PROFILES if p.source == "ax")
    stored = profile_to_json(ax)
    assert stored["sheet_labels"] == {"41": "monitoring", "49": "subscriptions"}
    assert {"header": "SERIAL", "field": "serial", "kind": "key"} in stored["columns"]
    assert stored["signature"] == sorted(stored["signature"])
