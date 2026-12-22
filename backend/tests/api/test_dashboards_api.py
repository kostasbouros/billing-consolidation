"""Dashboards API (phase-6 spec, plan 6.6, ADR 0006): catalogue, dashboards, copy, reset, shares."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.auth.passwords import hash_password
from app.dashboards.catalogue import DEFAULT_LAYOUT
from tests.api.portal import PASSWORD, ROLES, Portal

SEVEN = {
    "kpi_card",
    "outcome_bar",
    "trend_12m",
    "top_customers_by_gap",
    "unexplained_matrix",
    "import_status",
    "device_list",
}


@pytest.mark.parametrize("role", ["viewer", "auditor"])
def test_the_catalogue_lists_seven_types_with_schemas(portal: Portal, role: str) -> None:
    with portal.client(role) as c:
        response = c.get("/api/v1/dashboard-widgets")
    assert response.status_code == 200, response.text
    body = response.json()
    assert {w["name"] for w in body} == SEVEN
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
    """A client signed in as a user made by _user (not one of the portal's five)."""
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
