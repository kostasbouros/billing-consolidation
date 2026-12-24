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
    assert {"header": "SERIAL", "field": "serial", "kind": "key", "required": True} in stored[
        "columns"
    ]
    assert {"header": "SIM", "field": "sim", "kind": "key", "required": False} in stored["columns"]
    assert stored["signature"] == sorted(stored["signature"])


def test_a_definition_stored_before_optional_columns_needs_every_column() -> None:
    stored = profile_to_json(PROFILES[2])
    del stored["either"]
    for column in stored["columns"]:
        del column["required"]
    old = profile_from_json("unit_listing", stored)
    assert all(c.required for c in old.columns)
    assert old.either == ()
