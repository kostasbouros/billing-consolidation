"""Command-line recovery of an Administrator (phase-5 spec open_risks[1]): run on the server when
the password or the authenticator is lost and no other Administrator can help. Audited; the
link is printed once and stored only as a hash."""

import asyncio
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.auth import reset_admin, totp
from tests.api.portal import NOW, Portal

NOW_TS = int(NOW.timestamp())
WHEN = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)


def recover(portal: Portal, email: str, **flags: bool) -> Any:
    return asyncio.run(reset_admin.recover(portal.sm, email, now=WHEN, **flags))


def enrolled_admin(portal: Portal) -> None:
    with portal.client("administrator") as c:
        secret = c.post("/api/v1/auth/totp/enroll").json()["secret"]
        c.post("/api/v1/auth/totp/confirm", json={"code": totp.code_at(secret, NOW_TS)})


def test_clearing_the_authenticator_lets_the_administrator_enrol_again(portal: Portal) -> None:
    enrolled_admin(portal)
    admin = portal.user_ids["administrator"]
    mark = len(portal.audit())
    assert recover(portal, "Administrator@Example.test", password=False, totp=True) is None

    assert portal.query(
        "SELECT totp_secret_enc, totp_confirmed_at, totp_last_step FROM core.app_user "
        "WHERE id = :u",
        u=admin,
    ) == [(None, None, None)]
    assert portal.query("SELECT count(*) FROM core.recovery_code WHERE user_id = :u", u=admin) == [
        (0,)
    ]
    assert portal.query("SELECT count(*) FROM core.user_session WHERE user_id = :u", u=admin) == [
        (0,)
    ]
    (row,) = portal.audit()[mark:]
    assert (row["action"], row["entity"], row["entity_id"]) == (
        "admin.recover_totp",
        "user",
        str(admin),
    )
    assert row["actor_id"] is None  # run on the server, not by a signed-in user
    assert row["before"]["totp_confirmed_at"] is not None
    assert row["after"]["totp_confirmed_at"] is None
    with portal.client("administrator", mfa_done=False) as c:
        assert c.get("/api/v1/auth/me").json()["mfa"] == "enrolment_required"


def test_a_password_link_is_returned_once_and_works(portal: Portal) -> None:
    mark = len(portal.audit())
    url = recover(portal, "administrator@example.test", password=True, totp=False)
    token = url.split("#token=", 1)[1]
    with TestClient(portal.app, base_url="https://testserver") as anonymous:
        done = anonymous.post(
            "/api/v1/auth/password/reset",
            json={"token": token, "new_password": "a-recovered-passphrase"},
        )
    assert done.status_code == 204
    (issued,) = [r for r in portal.audit()[mark:] if r["action"] == "admin.recover_password"]
    assert (issued["entity"], issued["actor_id"]) == ("password_reset", None)
    assert token not in str(portal.audit())


def test_only_an_administrator_can_be_recovered(portal: Portal) -> None:
    mark = len(portal.audit())
    with pytest.raises(reset_admin.RecoveryRefused, match="not an administrator"):
        recover(portal, "analyst@example.test", password=True, totp=True)
    with pytest.raises(reset_admin.RecoveryRefused, match="no user"):
        recover(portal, "nobody@example.test", password=True, totp=False)
    assert portal.audit()[mark:] == []


def test_the_command_needs_an_e_mail_and_at_least_one_thing_to_recover(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as no_flags:
        reset_admin.main(["--email", "a@example.test"])
    assert no_flags.value.code == 2
    with pytest.raises(SystemExit) as no_email:
        reset_admin.main(["--password"])
    assert no_email.value.code == 2
