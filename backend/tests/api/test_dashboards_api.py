"""Dashboards API (phase-6 spec, plan 6.6, ADR 0006): catalogue, dashboards, copy, reset, shares."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.auth.passwords import hash_password
from app.dashboards.catalogue import DEFAULT_LAYOUT
from tests.api.portal import PASSWORD, ROLES, Portal

TYPES = {
    "kpi_card",
    "outcome_bar",
    "trend_12m",
    "top_customers_by_gap",
    "unexplained_matrix",
    "import_status",
    "device_list",
    "connections_by_product",
    "connections_b2b",
    "connections_b2c",
}


@pytest.mark.parametrize("role", ["viewer", "auditor"])
def test_the_catalogue_lists_every_type_with_schemas(portal: Portal, role: str) -> None:
    with portal.client(role) as c:
        response = c.get("/api/v1/dashboard-widgets")
    assert response.status_code == 200, response.text
    body = response.json()
    assert {w["name"] for w in body} == TYPES
    for w in body:
        assert w["version"] == 1
        assert w["config_schema"]["type"] == "object"
    kpi = next(w for w in body if w["name"] == "kpi_card")
    assert "business_line" in kpi["dimensions"]


KPI = {"id": "k1", "type": "kpi_card", "version": 1, "config": {"kpi": "devices"}}
LAYOUT = {"widgets": [{**KPI, "x": 0, "y": 0, "w": 2, "h": 2}]}
URL = "/api/v1/dashboards"


@contextmanager
def _as(portal: Portal, email: str) -> Iterator[TestClient]:
    """A client signed in as a user made by _user (not one of the portal's own)."""
    with TestClient(portal.app, base_url="https://testserver") as c:
        response = c.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
        assert response.status_code == 204, response.text
        c.headers["X-CSRF-Token"] = c.cookies.get("portal_csrf") or ""
        yield c


def _user(portal: Portal, email: str, role: str) -> int:
    ((user_id,),) = portal.query(
        "INSERT INTO core.app_user (email, display_name, password_hash) "
        "VALUES (:e, :e, :h) RETURNING id",
        e=email,
        h=hash_password(PASSWORD),
    )
    portal.query(
        "INSERT INTO core.user_role (user_id, role_id) "
        "SELECT :u, id FROM core.role WHERE code = :r RETURNING user_id",
        u=user_id,
        r=role,
    )
    return int(user_id)


def _create(c: TestClient, name: str = "Mine") -> dict[str, Any]:
    response = c.post(URL, json={"name": name, "layout": LAYOUT})
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def _default_id(c: TestClient) -> int:
    (d,) = [d for d in c.get(URL).json() if d["kind"] == "default"]
    return int(d["id"])


def test_an_analyst_creates_reads_and_lists_a_dashboard(portal: Portal) -> None:
    with portal.client("analyst") as c:
        response = c.post(URL, json={"name": "Mine", "layout": LAYOUT})
        assert response.status_code == 201, response.text
        assert response.headers["ETag"]
        created = response.json()
        got = c.get(f"{URL}/{created['id']}")
        assert got.status_code == 200
        assert got.json() == created
        assert got.headers["ETag"] == response.headers["ETag"]
        listed = [d for d in c.get(URL).json() if d["id"] == created["id"]]
    assert created["layout"] == LAYOUT
    assert created["kind"] == "own"
    assert created["editable"] is True
    assert listed == [
        {
            "id": created["id"],
            "name": "Mine",
            "kind": "own",
            "owner_id": portal.user_ids["analyst"],
            "editable": True,
            "team": None,
        }
    ]


@pytest.mark.parametrize("role", ROLES)
def test_everyone_lists_the_default_once(portal: Portal, role: str) -> None:
    with portal.client(role) as c:
        body = c.get(URL).json()
        default = [d for d in body if d["kind"] == "default"]
        assert len(default) == 1
        assert default[0]["editable"] is (role != "auditor")
        assert c.get(f"{URL}/{default[0]['id']}").json()["layout"] == DEFAULT_LAYOUT


def test_an_auditor_cannot_create(portal: Portal) -> None:
    with portal.client("auditor") as c:
        assert c.post(URL, json={"name": "x", "layout": LAYOUT}).status_code == 403


def test_a_bad_widget_config_is_422(portal: Portal) -> None:
    bad = {"widgets": [{**LAYOUT["widgets"][0], "config": {"kpi": "x", "filters": {"plate": 1}}}]}
    with portal.client("analyst") as c:
        assert c.post(URL, json={"name": "x", "layout": bad}).status_code == 422
        assert c.post(URL, json={"name": "", "layout": LAYOUT}).status_code == 422


def test_someone_elses_dashboard_is_404(portal: Portal) -> None:
    with portal.client("analyst") as c:
        mine = _create(c)
    with portal.client("viewer") as c:
        url = f"{URL}/{mine['id']}"
        assert c.get(url).status_code == 404
        assert c.patch(url, json={"name": "x"}, headers={"If-Match": "*"}).status_code == 404
        assert c.delete(url).status_code == 404
        assert c.get(f"{URL}/999999").status_code == 404


def test_a_stale_if_match_is_412_and_changes_nothing(portal: Portal) -> None:
    with portal.client("analyst") as c:
        url = f"{URL}/{_create(c)['id']}"
        first = c.get(url).headers["ETag"]
        saved = c.patch(url, json={"name": "Renamed"}, headers={"If-Match": first})
        assert saved.status_code == 200, saved.text
        assert saved.headers["ETag"] != first
        stale = c.patch(url, json={"name": "Lost"}, headers={"If-Match": first})
        assert stale.status_code == 412
        assert c.get(url).json()["name"] == "Renamed"


def test_patch_without_if_match_is_428(portal: Portal) -> None:
    with portal.client("analyst") as c:
        url = f"{URL}/{_create(c)['id']}"
        assert c.patch(url, json={"name": "x"}).status_code == 428


def _save_default(c: TestClient, layout: dict[str, Any]) -> Any:
    url = f"{URL}/{_default_id(c)}"
    return c.patch(url, json={"layout": layout}, headers={"If-Match": c.get(url).headers["ETag"]})


def test_saving_the_default_as_an_analyst_makes_their_own_copy(portal: Portal) -> None:
    with portal.client("analyst") as c:
        system_id = _default_id(c)
        saved = _save_default(c, LAYOUT)
        assert saved.status_code == 200, saved.text
        copy = saved.json()
        assert copy["id"] != system_id
        assert copy["kind"] == "default"
        assert copy["layout"] == LAYOUT
        assert _default_id(c) == copy["id"]  # the copy now stands in for the default
        again = c.patch(
            f"{URL}/{copy['id']}",
            json={"name": "Still mine"},
            headers={"If-Match": c.get(f"{URL}/{copy['id']}").headers["ETag"]},
        )
        assert again.status_code == 200
        assert again.json()["id"] == copy["id"]
    with portal.client("viewer") as c:
        assert c.get(f"{URL}/{_default_id(c)}").json()["layout"] == DEFAULT_LAYOUT
    rows = portal.query(
        "SELECT count(*) FROM core.dashboard WHERE owner_id = :u", u=portal.user_ids["analyst"]
    )
    assert rows == [(1,)]


def test_saving_onto_the_system_default_with_a_copy_already_is_409(portal: Portal) -> None:
    with portal.client("analyst") as c:
        system_id = _default_id(c)
        assert _save_default(c, LAYOUT).status_code == 200
        url = f"{URL}/{system_id}"
        second = c.patch(
            url, json={"name": "Again"}, headers={"If-Match": c.get(url).headers["ETag"]}
        )
        assert second.status_code == 409, second.text


def test_only_an_administrator_edits_the_system_default(portal: Portal) -> None:
    with portal.client("administrator") as c:
        system_id = _default_id(c)
        saved = _save_default(c, LAYOUT)
        assert saved.status_code == 200, saved.text
        assert saved.json()["id"] == system_id
    with portal.client("viewer") as c:
        assert c.get(f"{URL}/{_default_id(c)}").json()["layout"] == LAYOUT


def test_an_auditor_cannot_save_the_default(portal: Portal) -> None:
    with portal.client("auditor") as c:
        assert _save_default(c, LAYOUT).status_code == 403


def test_the_system_default_cannot_be_deleted(portal: Portal) -> None:
    with portal.client("administrator") as c:
        assert c.delete(f"{URL}/{_default_id(c)}").status_code == 403


def test_the_owner_deletes_their_dashboard(portal: Portal) -> None:
    with portal.client("analyst") as c:
        url = f"{URL}/{_create(c)['id']}"
        assert c.delete(url).status_code == 204
        assert c.get(url).status_code == 404


def test_create_update_delete_are_audited(portal: Portal) -> None:
    with portal.client("analyst") as c:
        made = _create(c)
        url = f"{URL}/{made['id']}"
        c.patch(url, json={"name": "B"}, headers={"If-Match": c.get(url).headers["ETag"]})
        c.delete(url)
    rows = [r for r in portal.audit() if r["entity"] == "dashboard"]
    assert [r["action"] for r in rows] == [
        "dashboard.create",
        "dashboard.update",
        "dashboard.delete",
    ]
    assert {r["actor_id"] for r in rows} == {portal.user_ids["analyst"]}
    assert {r["entity_id"] for r in rows} == {str(made["id"])}
    assert rows[1]["before"]["name"] == "Mine"
    assert rows[1]["after"]["name"] == "B"


def _share(c: TestClient, dashboard_id: int, **grantee: Any) -> Any:
    return c.post(f"{URL}/{dashboard_id}/shares", json=grantee)


def test_a_viewer_copies_a_dashboard_shared_with_them(portal: Portal) -> None:
    with portal.client("analyst") as c:
        mine = _create(c, "Fleet")
        assert _share(c, mine["id"], user_id=portal.user_ids["viewer"]).status_code == 201
    with portal.client("viewer") as c:
        url = f"{URL}/{mine['id']}"
        (listed,) = [d for d in c.get(URL).json() if d["id"] == mine["id"]]
        assert listed["kind"] == "shared"
        assert listed["editable"] is False
        etag = c.get(url).headers["ETag"]
        assert c.patch(url, json={"name": "x"}, headers={"If-Match": etag}).status_code == 403
        assert c.delete(url).status_code == 403
        copied = c.post(f"{url}/copy", json={})
        assert copied.status_code == 201, copied.text
        copy = copied.json()
    assert copy["name"] == "Fleet (copy)"
    assert copy["kind"] == "own"
    assert copy["owner_id"] == portal.user_ids["viewer"]
    assert copy["layout"] == LAYOUT


def test_an_auditor_sees_a_shared_dashboard_but_cannot_copy(portal: Portal) -> None:
    with portal.client("analyst") as c:
        mine = _create(c)
        assert _share(c, mine["id"], role="auditor").status_code == 201
    with portal.client("auditor") as c:
        assert c.get(f"{URL}/{mine['id']}").status_code == 200
        assert c.post(f"{URL}/{mine['id']}/copy", json={}).status_code == 403


def test_copying_a_dashboard_you_cannot_see_is_404(portal: Portal) -> None:
    with portal.client("analyst") as c:
        mine = _create(c)
    with portal.client("viewer") as c:
        assert c.post(f"{URL}/{mine['id']}/copy", json={}).status_code == 404


def test_a_role_share_follows_role_membership(portal: Portal) -> None:
    with portal.client("analyst") as c:
        mine = _create(c)
        assert _share(c, mine["id"], role="viewer").status_code == 201
    later = _user(portal, "later@example.test", "auditor")
    url = f"{URL}/{mine['id']}"
    with _as(portal, "later@example.test") as c:
        assert c.get(url).status_code == 404
    with portal.client("administrator") as c:
        assert c.post(f"/api/v1/users/{later}/roles", json={"role": "viewer"}).status_code < 300
    with _as(portal, "later@example.test") as c:
        assert c.get(url).status_code == 200
    with portal.client("administrator") as c:
        assert c.delete(f"/api/v1/users/{later}/roles/viewer").status_code < 300
    with _as(portal, "later@example.test") as c:
        assert c.get(url).status_code == 404


def test_reset_drops_the_personal_copy(portal: Portal) -> None:
    with portal.client("analyst") as c:
        system_id = _default_id(c)
        assert _save_default(c, LAYOUT).status_code == 200
        assert _default_id(c) != system_id
        assert c.post(f"{URL}/{system_id}/reset").status_code == 204
        assert _default_id(c) == system_id
        assert c.get(f"{URL}/{system_id}").json()["layout"] == DEFAULT_LAYOUT
        assert c.post(f"{URL}/{system_id}/reset").status_code == 204  # nothing to drop


def test_reset_is_only_for_the_default(portal: Portal) -> None:
    with portal.client("analyst") as c:
        mine = _create(c)
        assert c.post(f"{URL}/{mine['id']}/reset").status_code == 409
        assert c.get(f"{URL}/{mine['id']}").status_code == 200


def test_only_the_owner_manages_shares(portal: Portal) -> None:
    other = _user(portal, "other@example.test", "analyst")
    with portal.client("analyst") as c:
        private = _create(c, "Private")
        shared = _create(c, "Shared")
        made = _share(c, shared["id"], user_id=other)
        assert made.status_code == 201, made.text
        share = made.json()
        listed = c.get(f"{URL}/{shared['id']}/shares").json()
    assert listed == [share]
    assert share["grantee_user_id"] == other
    assert share["grantee_role"] is None
    with _as(portal, "other@example.test") as c:
        assert c.get(f"{URL}/{private['id']}/shares").status_code == 404
        assert c.get(f"{URL}/{shared['id']}/shares").status_code == 403
        assert _share(c, shared["id"], role="viewer").status_code == 403
        gone = c.delete(f"{URL}/{shared['id']}/shares/{share['id']}")
        assert gone.status_code == 403
    with portal.client("analyst") as c:
        assert c.delete(f"{URL}/{shared['id']}/shares/{share['id']}").status_code == 204
    with _as(portal, "other@example.test") as c:
        assert c.get(f"{URL}/{shared['id']}").status_code == 404


def test_a_share_names_exactly_one_known_grantee_once(portal: Portal) -> None:
    with portal.client("analyst") as c:
        d = _create(c)["id"]
        viewer = portal.user_ids["viewer"]
        assert _share(c, d).status_code == 422
        assert _share(c, d, user_id=viewer, role="viewer").status_code == 422
        assert _share(c, d, user_id=999999).status_code == 422
        assert _share(c, d, role="no_such_role").status_code == 422
        assert _share(c, d, user_id=viewer).status_code == 201
        assert _share(c, d, user_id=viewer).status_code == 409


def test_the_default_and_personal_copies_cannot_be_shared(portal: Portal) -> None:
    with portal.client("administrator") as c:
        assert _share(c, _default_id(c), role="viewer").status_code == 409
    with portal.client("analyst") as c:
        copy = _save_default(c, LAYOUT).json()
        assert _share(c, copy["id"], role="viewer").status_code == 409


def test_a_deactivated_owners_shared_dashboard_stays_visible_and_read_only(portal: Portal) -> None:
    owner = _user(portal, "leaver@example.test", "analyst")
    with _as(portal, "leaver@example.test") as c:
        d = _create(c)
        assert _share(c, d["id"], role="viewer").status_code == 201
    with portal.client("administrator") as c:
        assert c.delete(f"/api/v1/users/{owner}").status_code < 300
    with portal.client("viewer") as c:
        url = f"{URL}/{d['id']}"
        got = c.get(url)
        assert got.status_code == 200
        etag = got.headers["ETag"]
        assert c.patch(url, json={"name": "x"}, headers={"If-Match": etag}).status_code == 403


def test_copy_reset_and_shares_are_audited(portal: Portal) -> None:
    with portal.client("analyst") as c:
        d = _create(c)["id"]
        share = _share(c, d, role="viewer").json()
        c.delete(f"{URL}/{d}/shares/{share['id']}")
        c.post(f"{URL}/{d}/copy", json={"name": "Twin"})
        system_id = _default_id(c)
        _save_default(c, LAYOUT)
        c.post(f"{URL}/{system_id}/reset")
    actions = [r["action"] for r in portal.audit() if r["entity"].startswith("dashboard")]
    assert actions == [
        "dashboard.create",
        "dashboard_share.create",
        "dashboard_share.delete",
        "dashboard.copy",
        "dashboard.create",
        "dashboard.reset",
    ]


def test_reset_works_from_the_id_a_fresh_list_gives(portal: Portal) -> None:
    with portal.client("analyst") as c:
        system_id = _default_id(c)
        assert _save_default(c, LAYOUT).status_code == 200
    with portal.client("analyst") as c:  # a later session knows only what the list says
        listed_id = _default_id(c)
        assert listed_id != system_id
        assert c.post(f"{URL}/{listed_id}/reset").status_code == 204
        assert _default_id(c) == system_id


def test_grantees_list_active_users_without_emails_and_roles(portal: Portal) -> None:
    gone = _user(portal, "gone@example.test", "viewer")
    portal.query("UPDATE core.app_user SET is_active = false WHERE id = :u RETURNING id", u=gone)
    with portal.client("analyst") as c:
        response = c.get(f"{URL}/grantees")
    assert response.status_code == 200, response.text
    body = response.json()
    assert [u["display_name"] for u in body["users"]] == [
        "administrator",
        "auditor",
        "billing_manager",
        "operations",
        "viewer",
    ]
    assert all(set(u) == {"id", "display_name"} for u in body["users"])
    assert body["roles"] == [
        {"code": "administrator", "name": "Administrator"},
        {"code": "analyst", "name": "Analyst"},
        {"code": "auditor", "name": "Auditor"},
        {"code": "billing_manager", "name": "Billing manager"},
        {"code": "operations", "name": "Operations"},
        {"code": "viewer", "name": "Viewer"},
    ]


def test_grantees_need_dashboards_share(portal: Portal) -> None:
    with portal.client("auditor") as c:
        assert c.get(f"{URL}/grantees").status_code == 403
