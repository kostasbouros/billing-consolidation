"""Audit rows for user management and reset links (phase-5 spec): one row per change, in the
same transaction, with the allow-listed fields only; a refused request leaves no row."""

import json
from typing import Any

from fastapi.testclient import TestClient

from tests.api.portal import Portal

GOOD = "a-brand-new-passphrase"


def audit(portal: Portal) -> list[dict[str, Any]]:
    keys = ("action", "entity", "entity_id", "actor_id", "before", "after", "ip", "user_agent")
    rows = portal.query(
        "SELECT action, entity, entity_id, actor_id, before, after, ip, user_agent "
        "FROM audit.audit_log ORDER BY id"
    )
    out = []
    for r in rows:
        row = dict(zip(keys, r, strict=True))
        for k in ("before", "after"):
            if isinstance(row[k], str):
                row[k] = json.loads(row[k])
        out.append(row)
    return out


def make_user(c: TestClient, email: str = "new.person@example.test", **extra: Any) -> int:
    response = c.post("/api/v1/users", json={"email": email, "display_name": "New Person", **extra})
    assert response.status_code == 201, response.text
    user_id: int = response.json()["id"]
    return user_id


def test_creating_a_user_leaves_one_row(portal: Portal) -> None:
    admin = portal.user_ids["administrator"]
    with portal.client("administrator") as c:
        before = len(audit(portal))
        new_id = make_user(c, roles=["analyst"])

    rows = audit(portal)[before:]
    assert len(rows) == 1
    row = rows[0]
    assert (row["action"], row["entity"], row["entity_id"]) == ("user.create", "user", str(new_id))
    assert row["actor_id"] == admin
    assert row["before"] is None
    assert row["after"] == {
        "id": new_id,
        "email": "new.person@example.test",
        "display_name": "New Person",
        "is_active": True,
        "roles": ["analyst"],
    }
    assert row["user_agent"] == "testclient"


def test_editing_and_deactivating_record_before_and_after(portal: Portal) -> None:
    with portal.client("administrator") as c:
        new_id = make_user(c)
        start = len(audit(portal))
        assert c.patch(f"/api/v1/users/{new_id}", json={"display_name": "Renamed"}).is_success
        assert c.delete(f"/api/v1/users/{new_id}").status_code == 204

    update, deactivate = audit(portal)[start:]
    assert update["action"] == "user.update"
    assert update["before"]["display_name"] == "New Person"
    assert update["after"]["display_name"] == "Renamed"
    assert deactivate["action"] == "user.deactivate"
    assert deactivate["before"]["is_active"] is True
    assert deactivate["after"]["is_active"] is False


def test_role_changes_record_the_roles_and_a_repeat_adds_no_row(portal: Portal) -> None:
    with portal.client("administrator") as c:
        new_id = make_user(c)
        start = len(audit(portal))
        assert c.post(f"/api/v1/users/{new_id}/roles", json={"role": "analyst"}).is_success
        assert c.post(f"/api/v1/users/{new_id}/roles", json={"role": "analyst"}).is_success
        assert c.delete(f"/api/v1/users/{new_id}/roles/analyst").is_success
        assert c.delete(f"/api/v1/users/{new_id}/roles/analyst").is_success

    added, removed = audit(portal)[start:]
    assert added["action"] == "user.role_add"
    assert (added["before"]["roles"], added["after"]["roles"]) == ([], ["analyst"])
    assert removed["action"] == "user.role_remove"
    assert (removed["before"]["roles"], removed["after"]["roles"]) == (["analyst"], [])


def test_issuing_and_using_a_reset_link_leave_rows_without_the_token(portal: Portal) -> None:
    admin = portal.user_ids["administrator"]
    with portal.client("administrator") as c:
        new_id = make_user(c)
        start = len(audit(portal))
        link = c.post(f"/api/v1/users/{new_id}/reset-link").json()
    token = link["url"].split("#token=", 1)[1]
    with TestClient(portal.app, base_url="https://testserver") as anonymous:
        response = anonymous.post(
            "/api/v1/auth/password/reset", json={"token": token, "new_password": GOOD}
        )
        assert response.status_code == 204

    issued, used = audit(portal)[start:]
    assert (issued["action"], issued["entity"], issued["actor_id"]) == (
        "user.reset_link",
        "password_reset",
        admin,
    )
    assert issued["after"]["user_id"] == new_id
    assert issued["after"]["created_by"] == admin
    assert issued["after"]["used_at"] is None
    assert (used["action"], used["entity"], used["actor_id"]) == (
        "user.password_reset",
        "password_reset",
        new_id,
    )
    assert used["entity_id"] == issued["entity_id"]
    assert used["before"]["used_at"] is None
    assert used["after"]["used_at"] is not None
    everything = json.dumps(audit(portal), default=str)
    assert token not in everything
    assert GOOD not in everything
    assert "argon2" not in everything


def test_refused_requests_leave_no_row(portal: Portal) -> None:
    admin = portal.user_ids["administrator"]
    with portal.client("administrator") as c:
        make_user(c)
        start = len(audit(portal))
        assert (
            c.post(
                "/api/v1/users", json={"email": "NEW.person@example.test", "display_name": "Dup"}
            ).status_code
            == 409
        )
        assert (
            c.post(
                "/api/v1/users",
                json={"email": "x@example.test", "display_name": "X", "roles": ["nope"]},
            ).status_code
            == 422
        )
        assert c.delete(f"/api/v1/users/{admin}").status_code == 409
        assert c.patch("/api/v1/users/999999", json={"display_name": "Z"}).status_code == 404
        assert c.post("/api/v1/users/999999/reset-link").status_code == 404
    with TestClient(portal.app, base_url="https://testserver") as anonymous:
        assert (
            anonymous.post(
                "/api/v1/auth/password/reset", json={"token": "nope" * 10, "new_password": GOOD}
            ).status_code
            == 400
        )

    assert audit(portal)[start:] == []
