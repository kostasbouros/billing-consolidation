"""Sessions (phase-5 spec): refresh with a 24-hour cap from sign-in; changing one's password ends
the other sessions and keeps this one; deactivating a user ends all of theirs."""

from datetime import timedelta

from fastapi.testclient import TestClient

from tests.api.portal import PASSWORD, Portal

NEW = "a-different-long-passphrase"


def sessions(portal: Portal, role: str) -> int:
    ((n,),) = portal.query(
        "SELECT count(*) FROM core.user_session WHERE user_id = :u", u=portal.user_ids[role]
    )
    return int(n)


def login(portal: Portal, email: str, password: str) -> int:
    with TestClient(portal.app, base_url="https://testserver") as anonymous:
        status: int = anonymous.post(
            "/api/v1/auth/login", json={"email": email, "password": password}
        ).status_code
        return status


def test_refresh_extends_the_session_and_is_audited(portal: Portal) -> None:
    with portal.client("analyst") as c:
        # Signed in 1 hour ago with 1 minute left: refresh gives now + 8 h (TTL 480 min).
        portal.query(
            "UPDATE core.user_session SET created_at = now() - interval '1 hour', "
            "expires_at = now() + interval '1 minute' WHERE user_id = :u RETURNING id",
            u=portal.user_ids["analyst"],
        )
        mark = len(portal.audit())
        response = c.post("/api/v1/auth/refresh")
        assert response.status_code == 204, response.text
        assert "portal_session" in response.headers.get("set-cookie", "")
        ((left,),) = portal.query(
            "SELECT expires_at - now() FROM core.user_session WHERE user_id = :u",
            u=portal.user_ids["analyst"],
        )
        assert c.get("/api/v1/auth/me").status_code == 200

    assert timedelta(hours=7, minutes=59) < left <= timedelta(hours=8)
    (row,) = portal.audit()[mark:]
    assert (row["action"], row["entity"]) == ("auth.refresh", "session")
    assert "token_hash" not in row["after"]


def test_refresh_stops_at_24_hours_from_sign_in(portal: Portal) -> None:
    with portal.client("analyst") as c:
        portal.query(
            "UPDATE core.user_session SET created_at = now() - interval '20 hours', "
            "expires_at = now() + interval '1 minute' WHERE user_id = :u RETURNING id",
            u=portal.user_ids["analyst"],
        )
        assert c.post("/api/v1/auth/refresh").status_code == 204
        ((span,),) = portal.query(
            "SELECT expires_at - created_at FROM core.user_session WHERE user_id = :u",
            u=portal.user_ids["analyst"],
        )
    assert span == timedelta(hours=24)


def test_an_ended_session_cannot_be_refreshed(portal: Portal) -> None:
    with portal.client("analyst") as c:
        portal.query(
            "UPDATE core.user_session SET expires_at = now() - interval '1 second' "
            "WHERE user_id = :u RETURNING id",
            u=portal.user_ids["analyst"],
        )
        assert c.post("/api/v1/auth/refresh").status_code == 401


def test_changing_the_password_keeps_this_session_and_ends_the_others(portal: Portal) -> None:
    with portal.client("analyst") as here, portal.client("analyst") as elsewhere:
        assert sessions(portal, "analyst") == 2
        mark = len(portal.audit())
        response = here.post(
            "/api/v1/auth/password", json={"current_password": PASSWORD, "new_password": NEW}
        )
        assert response.status_code == 204, response.text
        assert here.get("/api/v1/auth/me").status_code == 200
        assert elsewhere.get("/api/v1/auth/me").status_code == 401

    assert login(portal, "analyst@example.test", PASSWORD) == 401
    assert login(portal, "analyst@example.test", NEW) == 204
    rows = [r for r in portal.audit()[mark:] if r["action"] == "auth.password_change"]
    assert len(rows) == 1
    assert rows[0]["actor_id"] == portal.user_ids["analyst"]
    assert NEW not in str(portal.audit())


def test_a_wrong_current_password_or_a_bad_new_one_changes_nothing(portal: Portal) -> None:
    with portal.client("analyst") as c:
        url = "/api/v1/auth/password"
        wrong = c.post(url, json={"current_password": "not-the-password", "new_password": NEW})
        short = c.post(url, json={"current_password": PASSWORD, "new_password": "short"})
        email = c.post(
            url,
            json={"current_password": PASSWORD, "new_password": "ANALYST@example.test"},
        )
    assert wrong.status_code == 400
    assert short.status_code == 422
    assert email.status_code == 422
    assert login(portal, "analyst@example.test", PASSWORD) == 204


def test_changing_the_password_needs_a_session_and_the_csrf_token(portal: Portal) -> None:
    body = {"current_password": PASSWORD, "new_password": NEW}
    with portal.client(None) as c:
        assert c.post("/api/v1/auth/password", json=body).status_code in (401, 403)
    with portal.client("analyst") as c:
        c.headers.pop("X-CSRF-Token")
        assert c.post("/api/v1/auth/password", json=body).status_code == 403


def test_deactivating_a_user_ends_their_sessions(portal: Portal) -> None:
    with portal.client("analyst") as analyst, portal.client("administrator") as admin:
        assert analyst.get("/api/v1/auth/me").status_code == 200
        assert admin.delete(f"/api/v1/users/{portal.user_ids['analyst']}").status_code == 204
        assert analyst.get("/api/v1/auth/me").status_code == 401
    assert sessions(portal, "analyst") == 0
