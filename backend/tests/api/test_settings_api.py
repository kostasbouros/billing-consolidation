"""Settings API (phase-5 spec): read with settings:read, change with settings:edit, ETag and
If-Match on every change, a typed and range-checked value, an audit row with before and after;
the sign-in limits, session length and the run job read the stored values."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.portal import PASSWORD, ROLES, Portal
from tests.api.test_publish_lock_api import _ran

URL = "/api/v1/settings"
READERS = ("administrator", "billing_manager")


def item(c: TestClient, key: str) -> tuple[dict[str, Any], str]:
    response = c.get(f"{URL}/{key}")
    assert response.status_code == 200, response.text
    return response.json(), response.headers["etag"]


def change(c: TestClient, key: str, value: Any, etag: str | None) -> Any:
    headers = {} if etag is None else {"If-Match": etag}
    return c.patch(f"{URL}/{key}", json={"value": value}, headers=headers)


@pytest.mark.parametrize("role", READERS)
def test_readers_see_every_setting_with_its_range(portal: Portal, role: str) -> None:
    with portal.client(role) as c:
        body = c.get(URL).json()
    keys = [s["key"] for s in body]
    assert keys == sorted(keys)
    silent = next(s for s in body if s["key"] == "silent_unit_days")
    assert {k: silent[k] for k in ("value", "minimum", "maximum", "decimals")} == {
        "value": 90,
        "minimum": 1,
        "maximum": 36500,
        "decimals": 0,
    }
    assert silent["description"]
    assert silent["etag"]


@pytest.mark.parametrize("role", [r for r in ROLES if r not in READERS])
def test_other_roles_cannot_read_settings(portal: Portal, role: str) -> None:
    with portal.client(role) as c:
        assert c.get(URL).status_code == 403


def test_an_administrator_changes_a_setting_with_if_match(portal: Portal) -> None:
    with portal.client("administrator") as c:
        before, etag = item(c, "silent_unit_days")
        assert before["etag"] == etag
        mark = len(portal.audit())
        response = change(c, "silent_unit_days", 120, etag)
        assert response.status_code == 200, response.text
        after, new_etag = item(c, "silent_unit_days")

    assert after["value"] == 120
    assert response.headers["etag"] == new_etag != etag
    (row,) = [r for r in portal.audit()[mark:] if r["action"] == "setting.update"]
    assert (row["entity"], row["entity_id"]) == ("setting", "silent_unit_days")
    assert (row["before"]["value"], row["after"]["value"]) == (90, 120)
    assert row["actor_id"] == portal.user_ids["administrator"]


def test_a_stale_or_missing_if_match_is_refused(portal: Portal) -> None:
    with portal.client("administrator") as c:
        _, etag = item(c, "upload_max_mb")
        assert change(c, "upload_max_mb", 60, etag).status_code == 200
        assert change(c, "upload_max_mb", 70, etag).status_code == 412  # stale
        assert change(c, "upload_max_mb", 70, None).status_code == 428  # missing
        assert item(c, "upload_max_mb")[0]["value"] == 60


@pytest.mark.parametrize("value", [0, 501, 1.5, "60", True, None])
def test_a_bad_value_is_422_and_changes_nothing(portal: Portal, value: Any) -> None:
    with portal.client("administrator") as c:
        _, etag = item(c, "upload_max_mb")
        mark = len(portal.audit())
        assert change(c, "upload_max_mb", value, etag).status_code == 422
        assert item(c, "upload_max_mb")[0]["value"] == 50
    assert [r for r in portal.audit()[mark:] if r["action"] == "setting.update"] == []


def test_an_unknown_key_is_404_and_a_billing_manager_cannot_change(portal: Portal) -> None:
    with portal.client("administrator") as c:
        assert c.get(f"{URL}/no_such_setting").status_code == 404
        assert change(c, "no_such_setting", 1, '"x"').status_code == 404
    with portal.client("billing_manager") as c:
        _, etag = item(c, "upload_max_mb")
        assert change(c, "upload_max_mb", 60, etag).status_code == 403


def login(portal: Portal, password: str) -> int:
    with TestClient(portal.app, base_url="https://testserver") as anonymous:
        status: int = anonymous.post(
            "/api/v1/auth/login", json={"email": "viewer@example.test", "password": password}
        ).status_code
        return status


def test_the_lockout_threshold_is_read_from_the_table(portal: Portal) -> None:
    with portal.client("administrator") as c:
        _, etag = item(c, "lockout_max_email_failures")
        assert change(c, "lockout_max_email_failures", 3, etag).status_code == 200
    for _ in range(3):
        assert login(portal, "wrong-password-here") == 401
    # 3 failures now lock the account: even the right password is refused.
    assert login(portal, PASSWORD) == 401


def test_the_session_length_is_read_from_the_table(portal: Portal) -> None:
    with portal.client("administrator") as c:
        _, etag = item(c, "session_ttl_minutes")
        assert change(c, "session_ttl_minutes", 60, etag).status_code == 200
    with portal.client("viewer"):
        ((span,),) = portal.query(
            "SELECT extract(epoch FROM expires_at - created_at) FROM core.user_session "
            "WHERE user_id = :u",
            u=portal.user_ids["viewer"],
        )
    assert int(span) == 60 * 60


def test_the_next_run_reads_the_silent_unit_days(portal: Portal) -> None:
    # Worked by hand from the definition (fixtures/EXPECTED.md): with 90 days, 7 unexplained
    # devices are silent; no listing row says more than 36500 days (100 years) ago, so none is.
    with portal.client("administrator") as c:
        _, etag = item(c, "silent_unit_days")
        assert change(c, "silent_unit_days", 36500, etag).status_code == 200
    run_id = _ran(portal)
    ((silent,),) = portal.query(
        "SELECT (totals->'kpi'->>'td_only_silent_90d')::int FROM recon.recon_run WHERE id = :r",
        r=run_id,
    )
    assert silent == 0
