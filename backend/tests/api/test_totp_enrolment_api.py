"""TOTP enrolment (phase-5 spec): administrators only; the secret is encrypted at rest and shown
once; confirming returns 8 one-time recovery codes that are stored only as hashes."""

import base64
import logging
import re
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_now, get_secret_box
from app.auth import totp
from tests.api.portal import NOW, Portal

ISSUER = "Billing Consolidation Portal"
ADMIN_EMAIL = "administrator@example.test"
NOW_TS = int(NOW.timestamp())


def enroll(c: TestClient) -> dict[str, Any]:
    response = c.post("/api/v1/auth/totp/enroll")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def test_an_administrator_enrols_and_gets_the_secret_and_the_uri_once(portal: Portal) -> None:
    with portal.client("administrator") as c:
        body = enroll(c)

    assert set(body) == {"secret", "otpauth_uri"}
    assert len(body["secret"]) == 32 and len(base64.b32decode(body["secret"])) == 20
    assert body["otpauth_uri"] == totp.provisioning_uri(body["secret"], ADMIN_EMAIL, ISSUER)


def test_the_secret_is_stored_encrypted_and_not_yet_confirmed(portal: Portal) -> None:
    with portal.client("administrator") as c:
        secret = enroll(c)["secret"]

    stored, confirmed, last_step = portal.query(
        "SELECT totp_secret_enc, totp_confirmed_at, totp_last_step FROM core.app_user "
        "WHERE id = :i",
        i=portal.user_ids["administrator"],
    )[0]
    assert stored and secret not in stored
    assert confirmed is None and last_step is None


@pytest.mark.parametrize("role", ["billing_manager", "analyst", "viewer", "auditor"])
def test_only_an_administrator_enrols(portal: Portal, role: str) -> None:
    with portal.client(role) as c:
        assert c.post("/api/v1/auth/totp/enroll").status_code == 403
        assert c.post("/api/v1/auth/totp/confirm", json={"code": "123456"}).status_code == 403


def test_confirming_with_the_right_code_returns_eight_recovery_codes(portal: Portal) -> None:
    with portal.client("administrator") as c:
        secret = enroll(c)["secret"]
        response = c.post("/api/v1/auth/totp/confirm", json={"code": totp.code_at(secret, NOW_TS)})

    assert response.status_code == 200
    codes = response.json()["recovery_codes"]
    assert set(response.json()) == {"recovery_codes"}
    assert len(codes) == 8 == len(set(codes))
    assert all(re.fullmatch(r"[A-Z2-7]{5}-[A-Z2-7]{5}", code) for code in codes)


def test_confirming_records_the_time_and_step_and_stores_only_hashes(portal: Portal) -> None:
    with portal.client("administrator") as c:
        secret = enroll(c)["secret"]
        codes = c.post(
            "/api/v1/auth/totp/confirm", json={"code": totp.code_at(secret, NOW_TS)}
        ).json()["recovery_codes"]

    confirmed, last_step = portal.query(
        "SELECT totp_confirmed_at, totp_last_step FROM core.app_user WHERE id = :i",
        i=portal.user_ids["administrator"],
    )[0]
    assert confirmed == NOW and last_step == NOW_TS // 30
    hashes = [r[0] for r in portal.query("SELECT code_hash FROM core.recovery_code")]
    assert len(hashes) == 8 and all(re.fullmatch(r"[0-9a-f]{64}", h) for h in hashes)
    plain = set(codes) | {code.replace("-", "") for code in codes}
    assert not set(hashes) & plain


def test_one_step_of_clock_skew_is_accepted_two_are_not(portal: Portal) -> None:
    with portal.client("administrator") as c:
        secret = enroll(c)["secret"]
        too_early = totp.code_at(secret, NOW_TS - 60)
        assert c.post("/api/v1/auth/totp/confirm", json={"code": too_early}).status_code == 400
        late = totp.code_at(secret, NOW_TS + 30)
        assert c.post("/api/v1/auth/totp/confirm", json={"code": late}).status_code == 200


def test_a_wrong_code_confirms_nothing(portal: Portal) -> None:
    with portal.client("administrator") as c:
        secret = enroll(c)["secret"]
        right = totp.code_at(secret, NOW_TS)
        wrong = f"{(int(right) + 1) % 10**6:06d}"
        response = c.post("/api/v1/auth/totp/confirm", json={"code": wrong})

    assert response.status_code == 400
    assert response.headers["content-type"] == "application/problem+json"
    assert portal.query("SELECT count(*) FROM core.recovery_code") == [(0,)]
    assert portal.query(
        "SELECT totp_confirmed_at FROM core.app_user WHERE id = :i",
        i=portal.user_ids["administrator"],
    ) == [(None,)]


def test_confirming_before_enrolling_is_409(portal: Portal) -> None:
    with portal.client("administrator") as c:
        assert c.post("/api/v1/auth/totp/confirm", json={"code": "123456"}).status_code == 409


def test_once_confirmed_neither_step_can_be_repeated(portal: Portal) -> None:
    with portal.client("administrator") as c:
        secret = enroll(c)["secret"]
        code = totp.code_at(secret, NOW_TS)
        assert c.post("/api/v1/auth/totp/confirm", json={"code": code}).status_code == 200

        assert c.post("/api/v1/auth/totp/enroll").status_code == 409
        assert c.post("/api/v1/auth/totp/confirm", json={"code": code}).status_code == 409

    assert portal.query("SELECT count(*) FROM core.recovery_code") == [(8,)]


def test_enrolling_again_before_confirming_replaces_the_secret(portal: Portal) -> None:
    with portal.client("administrator") as c:
        first = enroll(c)["secret"]
        second = enroll(c)["secret"]

        assert first != second
        stale = c.post("/api/v1/auth/totp/confirm", json={"code": totp.code_at(first, NOW_TS)})
        fresh = c.post("/api/v1/auth/totp/confirm", json={"code": totp.code_at(second, NOW_TS)})

    assert stale.status_code == 400 and fresh.status_code == 200


def test_a_code_is_checked_against_the_clock_the_server_uses(portal: Portal) -> None:
    with portal.client("administrator") as c:
        secret = enroll(c)["secret"]
        portal.app.dependency_overrides[get_now] = lambda: NOW + timedelta(minutes=10)

        response = c.post("/api/v1/auth/totp/confirm", json={"code": totp.code_at(secret, NOW_TS)})

    assert response.status_code == 400


@pytest.mark.parametrize("code", ["", "12345", "abcdef", "1234567"])
def test_a_malformed_code_is_422_or_400_never_a_crash(portal: Portal, code: str) -> None:
    with portal.client("administrator") as c:
        enroll(c)

        assert c.post("/api/v1/auth/totp/confirm", json={"code": code}).status_code in {400, 422}


def test_without_an_encryption_key_enrolment_is_503_and_stores_nothing(portal: Portal) -> None:
    portal.app.dependency_overrides.pop(get_secret_box)
    with portal.client("administrator") as c:
        response = c.post("/api/v1/auth/totp/enroll")

    assert response.status_code == 503
    assert portal.query(
        "SELECT totp_secret_enc FROM core.app_user WHERE id = :i",
        i=portal.user_ids["administrator"],
    ) == [(None,)]


def test_neither_the_secret_nor_a_code_reaches_the_log(
    portal: Portal, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    with portal.client("administrator") as c:
        secret = enroll(c)["secret"]
        code = totp.code_at(secret, NOW_TS)
        codes = c.post("/api/v1/auth/totp/confirm", json={"code": code}).json()["recovery_codes"]

    for sensitive in (secret, code, *codes):
        assert sensitive not in caplog.text
