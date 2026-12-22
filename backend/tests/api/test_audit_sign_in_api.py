"""Audit rows for signing in and out (phase-5 spec). A failed or refused sign-in has no actor and
holds only the SHA-256 of the e-mail, never the address (decided 2026-12-22)."""

import hashlib
import json
from datetime import timedelta

from fastapi.testclient import TestClient

from app.api.deps import get_now
from app.auth import totp
from tests.api.portal import NOW, PASSWORD, Portal

NOW_TS = int(NOW.timestamp())
LOGIN = "/api/v1/auth/login"


def sha(email: str) -> str:
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()


def login(portal: Portal, email: str, password: str) -> int:
    with TestClient(portal.app, base_url="https://testserver") as anonymous:
        status: int = anonymous.post(LOGIN, json={"email": email, "password": password}).status_code
        return status


def test_a_good_sign_in_leaves_one_row_with_the_user_as_actor(portal: Portal) -> None:
    start = len(portal.audit())
    assert login(portal, "analyst@example.test", PASSWORD) == 204

    (row,) = portal.audit()[start:]
    assert (row["action"], row["entity"]) == ("auth.login", "login_attempt")
    assert row["actor_id"] == portal.user_ids["analyst"]
    assert row["after"]["succeeded"] is True
    assert row["after"]["email_hash"] == sha("analyst@example.test")
    assert row["user_agent"] == "testclient"


def test_a_failed_sign_in_has_no_actor_and_no_address(portal: Portal) -> None:
    start = len(portal.audit())
    assert login(portal, "analyst@example.test", "wrong-password-here") == 401
    assert login(portal, "Nobody@Example.test", "wrong-password-here") == 401

    known, unknown = portal.audit()[start:]
    for row in (known, unknown):
        assert row["action"] == "auth.login_failed"
        assert row["actor_id"] is None
        assert row["after"]["succeeded"] is False
    assert unknown["after"]["email_hash"] == sha("nobody@example.test")
    text = json.dumps(portal.audit()[start:], default=str).lower()
    assert "@example.test" not in text
    assert "wrong-password-here" not in text


def test_a_locked_sign_in_is_audited_as_refused(portal: Portal) -> None:
    for _ in range(5):
        assert login(portal, "viewer@example.test", "wrong-password-here") == 401
    start = len(portal.audit())
    assert login(portal, "viewer@example.test", PASSWORD) == 401

    (row,) = portal.audit()[start:]
    assert row["action"] == "auth.login_refused"
    assert row["actor_id"] is None
    assert row["after"]["email_hash"] == sha("viewer@example.test")


def test_signing_out_leaves_a_row_for_the_session(portal: Portal) -> None:
    with portal.client("analyst") as c:
        start = len(portal.audit())
        assert c.post("/api/v1/auth/logout").status_code == 204

    (row,) = portal.audit()[start:]
    assert (row["action"], row["entity"]) == ("auth.logout", "session")
    assert row["actor_id"] == portal.user_ids["analyst"]
    assert row["before"]["user_id"] == portal.user_ids["analyst"]
    assert "token_hash" not in row["before"]


def test_totp_enrolment_and_the_second_step_are_audited_without_secrets(portal: Portal) -> None:
    admin = portal.user_ids["administrator"]
    with portal.client("administrator") as c:
        start = len(portal.audit())
        secret = c.post("/api/v1/auth/totp/enroll").json()["secret"]
        codes = c.post(
            "/api/v1/auth/totp/confirm", json={"code": totp.code_at(secret, NOW_TS)}
        ).json()["recovery_codes"]
    with portal.client("administrator", mfa_done=False) as c:
        signed_in = len(portal.audit())
        near = {totp.code_at(secret, NOW_TS + d) for d in (-30, 0, 30)}
        wrong_code = next(x for x in ("000000", "111111", "222222", "333333") if x not in near)
        assert c.post("/api/v1/auth/totp/verify", json={"code": wrong_code}).status_code == 401

    enrolled, confirmed = portal.audit()[start : start + 2]
    assert (enrolled["action"], enrolled["entity"], enrolled["actor_id"]) == (
        "auth.totp_enroll",
        "user",
        admin,
    )
    assert confirmed["action"] == "auth.totp_confirm"
    assert confirmed["after"]["totp_confirmed_at"] is not None
    (wrong,) = portal.audit()[signed_in:]
    assert (wrong["action"], wrong["actor_id"]) == ("auth.second_step_failed", admin)
    text = json.dumps(portal.audit(), default=str)
    assert secret not in text
    assert not any(code in text for code in codes)


def test_a_good_second_step_is_audited(portal: Portal) -> None:
    admin = portal.user_ids["administrator"]
    with portal.client("administrator") as c:
        secret = c.post("/api/v1/auth/totp/enroll").json()["secret"]
        c.post("/api/v1/auth/totp/confirm", json={"code": totp.code_at(secret, NOW_TS)})

    portal.app.dependency_overrides[get_now] = lambda: NOW + timedelta(seconds=60)
    with portal.client("administrator", mfa_done=False) as c:
        start = len(portal.audit())
        verify = c.post(
            "/api/v1/auth/totp/verify", json={"code": totp.code_at(secret, NOW_TS + 60)}
        )
        assert verify.status_code == 204, verify.text

    (row,) = portal.audit()[start:]
    assert (row["action"], row["actor_id"]) == ("auth.second_step", admin)
