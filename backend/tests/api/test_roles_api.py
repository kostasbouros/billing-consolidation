"""Roles read API (phase-5 spec): GET /roles and GET /permissions (roles:read); read-only.
The grants are hand-written in test_seed.py; here the API must return what the seed stored."""

from typing import Any

import pytest

from tests.api.portal import ROLES, Portal

READERS = ("administrator", "billing_manager", "auditor")


def seeded_grants(portal: Portal) -> dict[str, list[str]]:
    grants: dict[str, list[str]] = {}
    for role, perm in portal.query(
        "SELECT r.code, p.code FROM core.role r "
        "LEFT JOIN core.role_permission rp ON rp.role_id = r.id "
        "LEFT JOIN core.permission p ON p.id = rp.permission_id ORDER BY r.code, p.code"
    ):
        grants.setdefault(role, [])
        if perm is not None:
            grants[role].append(perm)
    return grants


@pytest.mark.parametrize("role", READERS)
def test_the_roles_returned_equal_the_seeded_grants(portal: Portal, role: str) -> None:
    with portal.client(role) as c:
        response = c.get("/api/v1/roles")
    assert response.status_code == 200, response.text
    body: list[dict[str, Any]] = response.json()
    assert {r["code"]: r["permissions"] for r in body} == seeded_grants(portal)
    viewer = next(r for r in body if r["code"] == "viewer")
    assert viewer == {
        "code": "viewer",
        "name": "Viewer",
        "permissions": [
            "dashboards:create",
            "dashboards:read",
            "dashboards:share",
            "periods:read",
            "runs:read",
        ],
    }


def test_permissions_are_listed_with_their_descriptions(portal: Portal) -> None:
    with portal.client("auditor") as c:
        body = c.get("/api/v1/permissions").json()
    stored = dict(portal.query("SELECT code, description FROM core.permission"))
    assert {p["code"]: p["description"] for p in body} == stored
    assert [p["code"] for p in body] == sorted(stored)
    assert stored["audit:read"] == "Read the audit log"


@pytest.mark.parametrize("role", [r for r in ROLES if r not in READERS])
def test_other_roles_get_403(portal: Portal, role: str) -> None:
    with portal.client(role) as c:
        assert c.get("/api/v1/roles").status_code == 403
        assert c.get("/api/v1/permissions").status_code == 403


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_no_write_route_exists(portal: Portal, method: str) -> None:
    with portal.client("administrator") as c:
        assert getattr(c, method)("/api/v1/roles").status_code == 405
        assert getattr(c, method)("/api/v1/permissions").status_code == 405
