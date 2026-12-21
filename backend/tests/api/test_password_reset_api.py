"""Reset links (phase-5 spec): an administrator issues a one-time link, no e-mail is sent."""

import logging
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_now
from tests.api.portal import NOW, PASSWORD, Portal

GOOD = "a-brand-new-passphrase"


def issue(c: TestClient, user_id: int) -> dict[str, Any]:
    response = c.post(f"/api/v1/users/{user_id}/reset-link")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def token_of(link: dict[str, Any]) -> str:
    return str(link["url"]).split("#token=", 1)[1]


def reset(portal: Portal, token: str, password: str = GOOD) -> Any:
    # No session and no CSRF header: the token in the body is the proof.
    with TestClient(portal.app, base_url="https://testserver") as anonymous:
        return anonymous.post(
            "/api/v1/auth/password/reset", json={"token": token, "new_password": password}
        )


def sign_in(portal: Portal, email: str, password: str) -> int:
    with TestClient(portal.app, base_url="https://testserver") as anonymous:
        status: int = anonymous.post(
            "/api/v1/auth/login", json={"email": email, "password": password}
        ).status_code
        return status


def test_an_administrator_gets_a_one_time_url_that_expires_in_24_hours(portal: Portal) -> None:
    with portal.client("administrator") as c:
        link = issue(c, portal.user_ids["analyst"])

    assert set(link) == {"url", "expires_at"}
    assert link["url"].startswith("http://localhost:5173/set-password#token=")
    assert len(token_of(link)) >= 40
    assert link["expires_at"] == (NOW + timedelta(hours=24)).isoformat().replace("+00:00", "Z")


def test_only_the_hash_of_the_token_is_stored(portal: Portal) -> None:
    with portal.client("administrator") as c:
        token = token_of(issue(c, portal.user_ids["analyst"]))

    rows = portal.query("SELECT token_hash, user_id FROM core.password_reset_token")
    assert len(rows) == 1 and rows[0][1] == portal.user_ids["analyst"]
    assert rows[0][0] != token and len(rows[0][0]) == 64
    assert portal.query(
        "SELECT count(*) FROM core.password_reset_token WHERE token_hash LIKE :t", t=f"%{token}%"
    ) == [(0,)]


def test_a_new_user_sets_a_password_and_signs_in(portal: Portal) -> None:
    with portal.client("administrator") as c:
        created = c.post(
            "/api/v1/users", json={"email": "fresh@example.test", "display_name": "Fresh"}
        ).json()
        token = token_of(issue(c, created["id"]))
    assert sign_in(portal, "fresh@example.test", GOOD) == 401  # no password yet

    assert reset(portal, token).status_code == 204

    assert sign_in(portal, "fresh@example.test", GOOD) == 204


def test_the_old_password_stops_working(portal: Portal) -> None:
    with portal.client("administrator") as c:
        token = token_of(issue(c, portal.user_ids["analyst"]))

    assert reset(portal, token).status_code == 204

    assert sign_in(portal, "analyst@example.test", PASSWORD) == 401
    assert sign_in(portal, "analyst@example.test", GOOD) == 204


def test_a_link_works_once(portal: Portal) -> None:
    with portal.client("administrator") as c:
        token = token_of(issue(c, portal.user_ids["analyst"]))
    assert reset(portal, token).status_code == 204

    again = reset(portal, token, "another-new-passphrase")

    assert again.status_code == 400
    assert again.headers["content-type"] == "application/problem+json"
    assert sign_in(portal, "analyst@example.test", "another-new-passphrase") == 401


def test_a_link_expires_at_24_hours(portal: Portal) -> None:
    with portal.client("administrator") as c:
        token = token_of(issue(c, portal.user_ids["analyst"]))

    portal.app.dependency_overrides[get_now] = lambda: NOW + timedelta(hours=24)
    assert reset(portal, token).status_code == 400

    portal.app.dependency_overrides[get_now] = lambda: NOW + timedelta(hours=24, seconds=-1)
    assert reset(portal, token).status_code == 204


def test_wrong_used_and_expired_links_all_look_the_same(portal: Portal) -> None:
    with portal.client("administrator") as c:
        used = token_of(issue(c, portal.user_ids["analyst"]))
        reset(portal, used)
        expired = token_of(issue(c, portal.user_ids["viewer"]))
    portal.app.dependency_overrides[get_now] = lambda: NOW + timedelta(days=2)

    bodies = [reset(portal, t).json() for t in (used, expired, "made-up-token-" + "x" * 30)]

    assert bodies[0] == bodies[1] == bodies[2]


def test_a_new_password_ends_every_session_of_that_user(portal: Portal) -> None:
    with portal.client("administrator") as admin, portal.client("analyst") as analyst:
        assert analyst.get("/api/v1/auth/me").status_code == 200
        token = token_of(issue(admin, portal.user_ids["analyst"]))

        assert reset(portal, token).status_code == 204

        assert analyst.get("/api/v1/auth/me").status_code == 401
        assert admin.get("/api/v1/auth/me").status_code == 200  # others are untouched


@pytest.mark.parametrize(
    "password", ["elevenchars", "analyst@example.test", "ANALYST@example.TEST"]
)
def test_a_weak_password_is_422_and_does_not_use_up_the_link(portal: Portal, password: str) -> None:
    with portal.client("administrator") as c:
        token = token_of(issue(c, portal.user_ids["analyst"]))

    assert reset(portal, password=password, token=token).status_code == 422

    assert reset(portal, token).status_code == 204


def test_twelve_characters_are_enough(portal: Portal) -> None:
    with portal.client("administrator") as c:
        token = token_of(issue(c, portal.user_ids["analyst"]))

    assert reset(portal, token, "twelve-chars").status_code == 204


def test_a_new_link_voids_the_earlier_unused_one(portal: Portal) -> None:
    with portal.client("administrator") as c:
        first = token_of(issue(c, portal.user_ids["analyst"]))
        second = token_of(issue(c, portal.user_ids["analyst"]))

    assert reset(portal, first).status_code == 400
    assert reset(portal, second).status_code == 204


def test_the_token_never_reaches_the_log(portal: Portal, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    with portal.client("administrator") as c:
        token = token_of(issue(c, portal.user_ids["analyst"]))
    reset(portal, token)
    reset(portal, token)

    assert token not in caplog.text
    assert GOOD not in caplog.text


def test_issuing_a_link_needs_users_manage_and_a_real_user(portal: Portal) -> None:
    uid = portal.user_ids["viewer"]
    for role in ("billing_manager", "analyst", "viewer", "auditor"):
        with portal.client(role) as c:
            assert c.post(f"/api/v1/users/{uid}/reset-link").status_code == 403
    with portal.client("administrator") as c:
        assert c.post("/api/v1/users/999999/reset-link").status_code == 404
