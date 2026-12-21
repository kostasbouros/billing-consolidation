"""The second sign-in step (phase-5 spec). An administrator's session is unverified until a TOTP
code or a recovery code is accepted; until then only /auth/me, logout and the TOTP endpoints
answer. A non-administrator never sees a second step."""

import logging
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_now
from app.auth import totp
from tests.api.portal import NOW, Portal

NOW_TS = int(NOW.timestamp())
ENROL = "/api/v1/auth/totp/enroll"
CONFIRM = "/api/v1/auth/totp/confirm"
VERIFY = "/api/v1/auth/totp/verify"


def enrol(portal: Portal) -> tuple[str, list[str]]:
    """The administrator enrols (confirming at NOW, so the last used step is NOW's)."""
    with portal.client("administrator") as c:
        secret: str = c.post(ENROL).json()["secret"]
        codes: list[str] = c.post(CONFIRM, json={"code": totp.code_at(secret, NOW_TS)}).json()[
            "recovery_codes"
        ]
    return secret, codes


def later(portal: Portal, seconds: int) -> None:
    portal.app.dependency_overrides[get_now] = lambda: NOW + timedelta(seconds=seconds)


def code(secret: str, seconds: int) -> str:
    return totp.code_at(secret, NOW_TS + seconds)


def me(c: TestClient) -> dict[str, Any]:
    body: dict[str, Any] = c.get("/api/v1/auth/me").json()
    return body


def test_an_administrator_who_has_not_enrolled_can_only_reach_enrolment(portal: Portal) -> None:
    with portal.client("administrator", mfa_done=False) as c:
        assert me(c)["mfa"] == "enrolment_required" and me(c)["permissions"] == []
        blocked = c.get("/api/v1/users")
        assert blocked.status_code == 403
        assert blocked.headers["content-type"] == "application/problem+json"
        assert blocked.json()["mfa"] == "enrolment_required"
        assert c.get("/api/v1/periods").status_code == 403
        assert c.post(ENROL).status_code == 200
        assert c.post("/api/v1/auth/logout").status_code == 204


def test_finishing_enrolment_opens_the_session_that_did_it(portal: Portal) -> None:
    with portal.client("administrator", mfa_done=False) as c:
        secret = c.post(ENROL).json()["secret"]
        assert c.get("/api/v1/users").status_code == 403

        assert c.post(CONFIRM, json={"code": code(secret, 0)}).status_code == 200

        assert c.get("/api/v1/users").status_code == 200
        assert me(c)["mfa"] == "ok" and "users:manage" in me(c)["permissions"]


def test_an_enrolled_administrator_must_enter_a_code(portal: Portal) -> None:
    enrol(portal)
    with portal.client("administrator", mfa_done=False) as c:
        assert me(c)["mfa"] == "code_required" and me(c)["permissions"] == []
        blocked = c.get("/api/v1/users")
        assert blocked.status_code == 403 and blocked.json()["mfa"] == "code_required"
        assert c.post(ENROL).status_code == 409  # cannot start over without the code


def test_a_right_code_opens_the_session(portal: Portal) -> None:
    secret, _ = enrol(portal)
    later(portal, 60)
    with portal.client("administrator", mfa_done=False) as c:
        assert c.post(VERIFY, json={"code": code(secret, 60)}).status_code == 204

        assert c.get("/api/v1/users").status_code == 200
        assert me(c)["mfa"] == "ok" and "users:manage" in me(c)["permissions"]


def test_the_code_that_confirmed_enrolment_cannot_open_a_session(portal: Portal) -> None:
    secret, _ = enrol(portal)  # confirmed with the code of NOW's step
    with portal.client("administrator", mfa_done=False) as c:
        assert c.post(VERIFY, json={"code": code(secret, 0)}).status_code == 401
        assert c.get("/api/v1/users").status_code == 403


def test_a_code_opens_only_one_session(portal: Portal) -> None:
    secret, _ = enrol(portal)
    later(portal, 60)
    with portal.client("administrator", mfa_done=False) as first:
        with portal.client("administrator", mfa_done=False) as second:
            assert first.post(VERIFY, json={"code": code(secret, 60)}).status_code == 204

            assert second.post(VERIFY, json={"code": code(secret, 60)}).status_code == 401


def test_one_step_of_clock_skew_is_accepted(portal: Portal) -> None:
    secret, _ = enrol(portal)
    later(portal, 90)
    with portal.client("administrator", mfa_done=False) as c:
        # The code of the step before the server's, but after the one used to confirm.
        assert c.post(VERIFY, json={"code": code(secret, 60)}).status_code == 204


def test_a_wrong_code_is_401_and_a_lock_looks_the_same(portal: Portal) -> None:
    secret, _ = enrol(portal)
    later(portal, 60)
    right = code(secret, 60)
    wrong = f"{(int(right) + 1) % 10**6:06d}"
    with portal.client("administrator", mfa_done=False) as c:
        first = c.post(VERIFY, json={"code": wrong})
        for _ in range(4):
            c.post(VERIFY, json={"code": wrong})
        locked = c.post(VERIFY, json={"code": right})

    assert first.status_code == 401
    assert first.headers["content-type"] == "application/problem+json"
    assert locked.status_code == 401 and locked.json() == first.json()


def test_a_correct_password_does_not_clear_wrong_codes(portal: Portal) -> None:
    secret, _ = enrol(portal)
    later(portal, 60)
    right = code(secret, 60)
    wrong = f"{(int(right) + 1) % 10**6:06d}"
    with portal.client("administrator", mfa_done=False) as c:
        for _ in range(4):
            c.post(VERIFY, json={"code": wrong})
    with portal.client("administrator", mfa_done=False) as again:  # password accepted anew
        again.post(VERIFY, json={"code": wrong})  # the fifth wrong code

        assert again.post(VERIFY, json={"code": right}).status_code == 401


def test_wrong_codes_are_recorded_under_a_hash_never_the_email(portal: Portal) -> None:
    secret, _ = enrol(portal)
    later(portal, 60)
    wrong = f"{(int(code(secret, 60)) + 1) % 10**6:06d}"
    before = portal.query("SELECT count(*) FROM core.login_attempt")[0][0]
    with portal.client("administrator", mfa_done=False) as c:
        c.post(VERIFY, json={"code": wrong})

    rows = portal.query(
        "SELECT email_hash, succeeded FROM core.login_attempt ORDER BY id DESC LIMIT 1"
    )
    assert portal.query("SELECT count(*) FROM core.login_attempt")[0][0] == before + 2  # login too
    assert len(rows[0][0]) == 64 and "administrator" not in rows[0][0] and rows[0][1] is False


def test_a_recovery_code_works_once_whatever_its_case_or_dash(portal: Portal) -> None:
    _, codes = enrol(portal)
    typed = codes[0].replace("-", "").lower()
    with portal.client("administrator", mfa_done=False) as first:
        assert first.post(VERIFY, json={"code": typed}).status_code == 204
        assert first.get("/api/v1/users").status_code == 200
    with portal.client("administrator", mfa_done=False) as second:
        assert second.post(VERIFY, json={"code": codes[0]}).status_code == 401
        assert second.post(VERIFY, json={"code": codes[1]}).status_code == 204

    assert portal.query("SELECT count(*) FROM core.recovery_code WHERE used_at IS NOT NULL") == [
        (2,)
    ]


def test_a_recovery_code_does_not_move_the_totp_step(portal: Portal) -> None:
    _, codes = enrol(portal)
    with portal.client("administrator", mfa_done=False) as c:
        c.post(VERIFY, json={"code": codes[0]})

    assert portal.query(
        "SELECT totp_last_step FROM core.app_user WHERE id = :i",
        i=portal.user_ids["administrator"],
    ) == [(NOW_TS // 30,)]


def test_a_verified_session_asking_again_is_204_and_consumes_nothing(portal: Portal) -> None:
    secret, _ = enrol(portal)
    later(portal, 60)
    with portal.client("administrator", mfa_done=False) as c:
        assert c.post(VERIFY, json={"code": code(secret, 60)}).status_code == 204
        assert c.post(VERIFY, json={"code": "000000"}).status_code == 204

    assert portal.query("SELECT count(*) FROM core.login_attempt WHERE succeeded = false") == [(0,)]


@pytest.mark.parametrize("role", ["billing_manager", "analyst", "viewer", "auditor"])
def test_other_roles_never_see_a_second_step(portal: Portal, role: str) -> None:
    with portal.client(role) as c:
        assert me(c)["mfa"] == "ok"
        assert c.post(VERIFY, json={"code": "123456"}).status_code == 403
        assert c.get("/api/v1/periods").status_code == 200


def test_an_administrator_who_never_enrolled_gets_409_on_verify(portal: Portal) -> None:
    with portal.client("administrator", mfa_done=False) as c:
        assert c.post(VERIFY, json={"code": "123456"}).status_code == 409


def test_granting_the_administrator_role_gates_a_session_already_open(portal: Portal) -> None:
    with portal.client("analyst") as c:
        assert c.get("/api/v1/periods").status_code == 200
        portal.query(
            "INSERT INTO core.user_role (user_id, role_id) "
            "SELECT :u, id FROM core.role WHERE code = 'administrator' RETURNING user_id",
            u=portal.user_ids["analyst"],
        )

        assert c.get("/api/v1/periods").status_code == 403
        assert me(c)["mfa"] == "enrolment_required"


def test_no_code_reaches_the_log(portal: Portal, caplog: pytest.LogCaptureFixture) -> None:
    secret, codes = enrol(portal)
    later(portal, 60)
    caplog.set_level(logging.DEBUG)
    with portal.client("administrator", mfa_done=False) as c:
        c.post(VERIFY, json={"code": "000001"})
        c.post(VERIFY, json={"code": code(secret, 60)})
    with portal.client("administrator", mfa_done=False) as c:
        c.post(VERIFY, json={"code": codes[2]})

    for sensitive in (secret, code(secret, 60), *codes, "000001"):
        assert sensitive not in caplog.text
