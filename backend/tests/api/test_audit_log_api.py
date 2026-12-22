"""GET /audit-log (phase-5 spec): audit:read (Administrator, Auditor) only; filters by actor,
action, entity and date range; newest first in cursor pages of up to 200."""

from datetime import datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.portal import ROLES, Portal

URL = "/api/v1/audit-log"
# Rows written by signing in carry today's time; every query ends before it.
END = "2026-12-06T00:00:00Z"


def seed(portal: Portal) -> None:
    """Five rows at known times, written straight to the table."""
    admin = portal.user_ids["administrator"]
    analyst = portal.user_ids["analyst"]
    rows = [
        (admin, "user.create", "user", "2026-12-01T09:00:00+00:00"),
        (admin, "user.update", "user", "2026-12-02T09:00:00+00:00"),
        (analyst, "run.create", "run", "2026-12-03T09:00:00+00:00"),
        (None, "auth.login_failed", "login_attempt", "2026-12-04T09:00:00+00:00"),
        (analyst, "export.create", "job", "2026-12-05T09:00:00+00:00"),
    ]
    for actor, action, entity, at in rows:
        portal.query(
            "INSERT INTO audit.audit_log (actor_id, action, entity, entity_id, after, at) "
            "VALUES (:a, :ac, :e, '1', CAST(:after AS jsonb), :at) "
            "RETURNING id",
            a=actor,
            ac=action,
            e=entity,
            after='{"id": 1}',
            at=datetime.fromisoformat(at),
        )


def get(c: TestClient, **params: Any) -> dict[str, Any]:
    response = c.get(URL, params=params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


@pytest.mark.parametrize("role", ["administrator", "auditor"])
def test_administrator_and_auditor_read_the_log_newest_first(portal: Portal, role: str) -> None:
    seed(portal)
    with portal.client(role) as c:
        body = get(c, until=END)

    assert [i["action"] for i in body["items"]] == [
        "export.create",
        "auth.login_failed",
        "run.create",
        "user.update",
        "user.create",
    ]
    item = body["items"][0]
    assert set(item) == {
        "id",
        "at",
        "actor_id",
        "action",
        "entity",
        "entity_id",
        "before",
        "after",
        "ip",
        "user_agent",
    }
    assert item["after"] == {"id": 1}


@pytest.mark.parametrize("role", [r for r in ROLES if r not in ("administrator", "auditor")])
def test_other_roles_get_403(portal: Portal, role: str) -> None:
    with portal.client(role) as c:
        assert c.get(URL).status_code == 403


def test_no_session_gets_401(portal: Portal) -> None:
    with portal.client(None) as c:
        assert c.get(URL).status_code == 401


def test_filters_by_actor_action_entity_and_dates(portal: Portal) -> None:
    seed(portal)
    analyst = portal.user_ids["analyst"]
    with portal.client("auditor") as c:
        by_actor = get(c, actor_id=analyst, until=END)
        by_action = get(c, action="user.update", until=END)
        by_entity = get(c, entity="user", until=END)
        by_dates = get(c, since="2026-12-02T09:00:00Z", until="2026-12-04T09:00:00Z")

    assert [i["action"] for i in by_actor["items"]] == ["export.create", "run.create"]
    assert [i["action"] for i in by_action["items"]] == ["user.update"]
    assert [i["action"] for i in by_entity["items"]] == ["user.update", "user.create"]
    # since is inclusive, until exclusive.
    assert [i["action"] for i in by_dates["items"]] == ["run.create", "user.update"]


def test_cursor_pages_walk_the_whole_log_once(portal: Portal) -> None:
    seed(portal)
    with portal.client("auditor") as c:
        first = get(c, limit=2, until=END)
        second = get(c, limit=2, until=END, cursor=first["next_cursor"])
        third = get(c, limit=2, until=END, cursor=second["next_cursor"])

    walked = [i["action"] for p in (first, second, third) for i in p["items"]]
    assert walked == [
        "export.create",
        "auth.login_failed",
        "run.create",
        "user.update",
        "user.create",
    ]
    assert third["next_cursor"] is None


def test_a_limit_over_200_or_a_bad_cursor_is_422(portal: Portal) -> None:
    with portal.client("auditor") as c:
        assert c.get(URL, params={"limit": 201}).status_code == 422
        assert c.get(URL, params={"cursor": "abc"}).status_code == 422
