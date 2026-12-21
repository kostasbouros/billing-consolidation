"""Users API (phase-5 spec): users:manage, never a password or secret in a response."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.portal import ROLES, Portal

USER_KEYS = {"id", "email", "display_name", "is_active", "roles"}


def make_user(
    c: TestClient, email: str = "new.person@example.test", **extra: Any
) -> dict[str, Any]:
    body = {"email": email, "display_name": "New Person", **extra}
    response = c.post("/api/v1/users", json=body)
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


def test_an_administrator_creates_a_user_with_roles(portal: Portal) -> None:
    with portal.client("administrator") as c:
        created = make_user(c, roles=["analyst", "viewer"])

    assert set(created) == USER_KEYS
    assert created["email"] == "new.person@example.test"
    assert created["display_name"] == "New Person"
    assert created["is_active"] is True
    assert created["roles"] == ["analyst", "viewer"]


def test_a_new_user_has_no_password_yet_and_responses_hold_no_secrets(portal: Portal) -> None:
    with portal.client("administrator") as c:
        created = make_user(c)
        listed = c.get("/api/v1/users")
        one = c.get(f"/api/v1/users/{created['id']}")

    assert portal.query(
        "SELECT password_hash FROM core.app_user WHERE id = :i", i=created["id"]
    ) == [(None,)]
    for text in (listed.text, one.text):
        assert "password" not in text.lower() and "totp" not in text.lower()
        assert "hash" not in text.lower()


def test_the_list_holds_everyone_sorted_by_email_with_their_roles(portal: Portal) -> None:
    with portal.client("administrator") as c:
        make_user(c, "aaa@example.test", roles=["auditor"])
        listed = c.get("/api/v1/users").json()

    assert [u["email"] for u in listed] == sorted(u["email"].lower() for u in listed)
    assert len(listed) == len(ROLES) + 1
    assert all(set(u) == USER_KEYS for u in listed)
    by_email = {u["email"]: u for u in listed}
    assert by_email["analyst@example.test"]["roles"] == ["analyst"]
    assert by_email["aaa@example.test"]["roles"] == ["auditor"]


def test_a_duplicate_email_is_409_whatever_the_case(portal: Portal) -> None:
    with portal.client("administrator") as c:
        make_user(c, "Same@Example.test")
        again = c.post(
            "/api/v1/users", json={"email": "  same@example.TEST ", "display_name": "Other"}
        )

    assert again.status_code == 409
    assert again.headers["content-type"] == "application/problem+json"


@pytest.mark.parametrize(
    "body",
    [
        {"email": "not-an-email", "display_name": "X"},
        {"email": "a@b", "display_name": "X"},
        {"email": "ok@example.test", "display_name": ""},
        {"email": "ok@example.test", "display_name": "X", "roles": ["nope"]},
    ],
)
def test_a_bad_new_user_is_422(portal: Portal, body: dict[str, Any]) -> None:
    with portal.client("administrator") as c:
        assert c.post("/api/v1/users", json=body).status_code == 422


def test_one_user_by_id_or_404(portal: Portal) -> None:
    with portal.client("administrator") as c:
        found = c.get(f"/api/v1/users/{portal.user_ids['viewer']}")
        missing = c.get("/api/v1/users/999999")

    assert found.status_code == 200 and found.json()["roles"] == ["viewer"]
    assert missing.status_code == 404


def test_patch_changes_the_name_and_the_active_flag(portal: Portal) -> None:
    uid = portal.user_ids["analyst"]
    with portal.client("administrator") as c:
        renamed = c.patch(f"/api/v1/users/{uid}", json={"display_name": "Ana Lyst"})
        off = c.patch(f"/api/v1/users/{uid}", json={"is_active": False})

    assert renamed.json()["display_name"] == "Ana Lyst" and renamed.json()["is_active"] is True
    assert off.json()["is_active"] is False and off.json()["display_name"] == "Ana Lyst"


def test_delete_deactivates_and_never_removes_the_row(portal: Portal) -> None:
    uid = portal.user_ids["analyst"]
    before = portal.query("SELECT count(*) FROM core.app_user")
    with portal.client("administrator") as c:
        assert c.delete(f"/api/v1/users/{uid}").status_code == 204
        assert c.delete(f"/api/v1/users/{uid}").status_code == 204  # again: still fine
        assert c.get(f"/api/v1/users/{uid}").json()["is_active"] is False

    assert portal.query("SELECT count(*) FROM core.app_user") == before
    assert portal.query("SELECT count(*) FROM core.user_role WHERE user_id = :i", i=uid) == [(1,)]


def test_missing_users_are_404_on_every_write(portal: Portal) -> None:
    with portal.client("administrator") as c:
        assert c.patch("/api/v1/users/999999", json={"is_active": False}).status_code == 404
        assert c.delete("/api/v1/users/999999").status_code == 404
        assert c.post("/api/v1/users/999999/roles", json={"role": "viewer"}).status_code == 404
        assert c.delete("/api/v1/users/999999/roles/viewer").status_code == 404


def test_roles_are_added_and_removed_for_someone_else(portal: Portal) -> None:
    uid = portal.user_ids["analyst"]
    with portal.client("administrator") as c:
        added = c.post(f"/api/v1/users/{uid}/roles", json={"role": "viewer"})
        again = c.post(f"/api/v1/users/{uid}/roles", json={"role": "viewer"})
        removed = c.delete(f"/api/v1/users/{uid}/roles/analyst")
        not_held = c.delete(f"/api/v1/users/{uid}/roles/auditor")

    assert added.status_code == 200 and added.json()["roles"] == ["analyst", "viewer"]
    assert again.json()["roles"] == ["analyst", "viewer"]  # adding twice changes nothing
    assert removed.json()["roles"] == ["viewer"]
    assert not_held.status_code == 200 and not_held.json()["roles"] == ["viewer"]


def test_an_unknown_role_is_422_when_added(portal: Portal) -> None:
    with portal.client("administrator") as c:
        response = c.post(f"/api/v1/users/{portal.user_ids['analyst']}/roles", json={"role": "x"})

    assert response.status_code == 422


def test_nobody_changes_their_own_roles(portal: Portal) -> None:
    me = portal.user_ids["administrator"]
    with portal.client("administrator") as c:
        assert c.post(f"/api/v1/users/{me}/roles", json={"role": "viewer"}).status_code == 403
        assert c.delete(f"/api/v1/users/{me}/roles/administrator").status_code == 403

    assert portal.query("SELECT count(*) FROM core.user_role WHERE user_id = :i", i=me) == [(1,)]


def test_the_last_active_administrator_cannot_be_deactivated(portal: Portal) -> None:
    me = portal.user_ids["administrator"]
    with portal.client("administrator") as c:
        assert c.patch(f"/api/v1/users/{me}", json={"is_active": False}).status_code == 409
        assert c.delete(f"/api/v1/users/{me}").status_code == 409
        assert c.get(f"/api/v1/users/{me}").json()["is_active"] is True


def test_with_a_second_administrator_the_first_may_step_down(portal: Portal) -> None:
    me = portal.user_ids["administrator"]
    with portal.client("administrator") as c:
        second = make_user(c, "second.admin@example.test", roles=["administrator"])

        assert c.patch(f"/api/v1/users/{me}", json={"is_active": False}).status_code == 200
        # The first is now inactive, so the second is the last active administrator.
        assert second["is_active"] is True


def test_an_inactive_administrator_does_not_count_as_one(portal: Portal) -> None:
    with portal.client("administrator") as c:
        second = make_user(c, "second.admin@example.test", roles=["administrator"])
        assert (
            c.patch(f"/api/v1/users/{second['id']}", json={"is_active": False}).status_code == 200
        )

        me = portal.user_ids["administrator"]
        assert c.patch(f"/api/v1/users/{me}", json={"is_active": False}).status_code == 409


@pytest.mark.parametrize("role", [r for r in ROLES if r != "administrator"])
def test_only_an_administrator_manages_users(portal: Portal, role: str) -> None:
    uid = portal.user_ids["viewer"]
    with portal.client(role) as c:
        assert c.get("/api/v1/users").status_code == 403
        assert (
            c.post("/api/v1/users", json={"email": "a@b.co", "display_name": "A"}).status_code
            == 403
        )
        assert c.get(f"/api/v1/users/{uid}").status_code == 403
        assert c.patch(f"/api/v1/users/{uid}", json={"is_active": False}).status_code == 403
        assert c.delete(f"/api/v1/users/{uid}").status_code == 403
        assert c.post(f"/api/v1/users/{uid}/roles", json={"role": "viewer"}).status_code == 403
        assert c.delete(f"/api/v1/users/{uid}/roles/viewer").status_code == 403


def test_the_last_administrator_role_cannot_be_removed_even_by_a_direct_call(
    portal: Portal,
) -> None:
    # Not reachable through the API (only an administrator calls it, and nobody edits their
    # own roles), so the guard in the database layer is tested directly.
    import asyncio

    from app.db import users

    async def attempt() -> None:
        async with portal.sm.begin() as db:
            await users.remove_role(db, portal.user_ids["administrator"], "administrator")

    with pytest.raises(users.LastAdministrator):
        asyncio.run(attempt())

    assert portal.query(
        "SELECT count(*) FROM core.user_role ur JOIN core.role r ON r.id = ur.role_id "
        "WHERE r.code = 'administrator'"
    ) == [(1,)]  # the refused change was rolled back
