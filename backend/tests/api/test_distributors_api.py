"""Distributors (ADR 0017): the list, the choice per 3DTracking file, and what a run stores.

Counts are worked out by hand from the few rows each test writes.
"""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.portal import Portal
from tests.api.test_several_files import _ax, _confirmed, _invoice, _run, _units
from tests.api.test_upload_api import FIXTURES, _files, _open, _upload


def _add(c: TestClient, name: str) -> int:
    response = c.post("/api/v1/distributors", json={"name": name})
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


def _list(c: TestClient) -> list[tuple[str, bool]]:
    return [(d["name"], d["removed"]) for d in c.get("/api/v1/distributors").json()]


def _set(c: TestClient, batch_id: int, distributor_id: int | None) -> Any:
    return c.put(f"/api/v1/imports/{batch_id}/distributor", json={"distributor_id": distributor_id})


def test_distributors_are_listed_by_name_and_can_be_renamed(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        png = _add(c, "  Papua   New Guinea ")
        _add(c, "Kenya")
        assert _list(c) == [("Kenya", False), ("Papua New Guinea", False)]
        renamed = c.patch(f"/api/v1/distributors/{png}", json={"name": "Austria"})
        assert renamed.json() == {
            "id": png,
            "name": "Austria",
            "region": None,
            "removed": False,
        }
        # Its own name written differently is no clash.
        assert c.patch(f"/api/v1/distributors/{png}", json={"name": "AUSTRIA"}).status_code == 200
    with portal.client("viewer") as c:
        assert _list(c) == [("AUSTRIA", False), ("Kenya", False)]


def test_a_name_in_use_is_refused_whatever_its_capitals_and_spaces(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        _add(c, "G4S Kenya")
        other = _add(c, "Brinks")
        assert c.post("/api/v1/distributors", json={"name": "g4s  KENYA "}).status_code == 409
        clash = c.patch(f"/api/v1/distributors/{other}", json={"name": "G4S KENYA"})
        assert clash.status_code == 409
        for bad in ("", "   ", "x" * 101):
            assert c.post("/api/v1/distributors", json={"name": bad}).status_code == 422
        assert _list(c) == [("Brinks", False), ("G4S Kenya", False)]


def test_an_unused_distributor_is_deleted_and_a_used_one_is_hidden(portal: Portal) -> None:
    _open(portal)
    with portal.client("billing_manager") as c:
        used, unused = _add(c, "Kenya"), _add(c, "Austria")
        sent = _upload(c, _files("invoice_3dt.xlsx"), distributor_id=str(used))
        assert sent.status_code == 202, sent.text
        assert c.delete(f"/api/v1/distributors/{unused}").json() == {"kept": False}
        assert c.delete(f"/api/v1/distributors/{used}").json() == {"kept": True}
        assert _list(c) == [("Kenya", True)]
        # Gone from the choices: not for a new file, not to rename, not to remove again.
        batch_id = sent.json()["batches"][0]["batch_id"]
        assert _set(c, batch_id, used).status_code == 422
        assert c.patch(f"/api/v1/distributors/{used}", json={"name": "K"}).status_code == 404
        assert c.delete(f"/api/v1/distributors/{used}").status_code == 404
        # Adding the name again brings the same one back.
        assert _add(c, "KENYA") == used
        assert _list(c) == [("KENYA", False)]


def test_changes_are_audited_without_the_name(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        d = _add(c, "Kenya")
        c.patch(f"/api/v1/distributors/{d}", json={"name": "Nigeria"})
        c.delete(f"/api/v1/distributors/{d}")
    rows = [r for r in portal.audit() if r["entity"] == "distributor"]
    assert [r["action"] for r in rows] == [
        "distributor.create",
        "distributor.rename",
        "distributor.remove",
    ]
    assert {r["actor_id"] for r in rows} == {portal.user_ids["billing_manager"]}
    assert "Kenya" not in str(rows) and "Nigeria" not in str(rows)


def test_the_choice_at_upload_stays_with_3dtracking_files_and_not_with_ax(portal: Portal) -> None:
    _open(portal)
    with portal.client("billing_manager") as c:
        d = _add(c, "Kenya")
        names = ("invoice_3dt.xlsx", "ax.xlsx", "unit_listing.xlsx")
        assert _upload(c, _files(*names), distributor_id=str(d)).status_code == 202
        portal.run_jobs()
        kept = {b["original_filename"]: b for b in c.get("/api/v1/imports").json()["items"]}
        assert [kept[n]["distributor_id"] for n in names] == [d, None, d]
        refused = _set(c, kept["ax.xlsx"]["id"], d)
        assert refused.status_code == 409


def test_an_upload_with_an_unknown_distributor_is_refused(portal: Portal) -> None:
    _open(portal)
    with portal.client("analyst") as c:
        assert _upload(c, _files("ax.xlsx"), distributor_id="999").status_code == 422
    assert portal.query("SELECT count(*) FROM staging.import_batch") == [(0,)]


def test_the_same_key_with_another_distributor_is_another_request(portal: Portal) -> None:
    _open(portal)
    with portal.client("billing_manager") as c:
        d = _add(c, "Kenya")
        files = _files("invoice_3dt.xlsx")
        assert _upload(c, files, key="k").status_code == 202
        assert _upload(c, files, key="k", distributor_id=str(d)).status_code == 422


def test_the_distributor_of_a_loaded_file_can_be_changed_until_the_month_is_locked(
    portal: Portal,
) -> None:
    _open(portal)
    with portal.client("billing_manager") as c:
        d = _add(c, "Kenya")
    batch_id = _confirmed(portal, FIXTURES / "invoice_3dt.xlsx")
    with portal.client("analyst") as c:
        assert _set(c, batch_id, d).json()["distributor_id"] == d
        assert _set(c, batch_id, None).json()["distributor_id"] is None
        assert _set(c, batch_id, 999).status_code == 422
        assert _set(c, 999, d).status_code == 404
    changes = [r for r in portal.audit() if r["action"] == "import.distributor"]
    assert [(r["before"]["distributor_id"], r["after"]["distributor_id"]) for r in changes] == [
        (None, d),
        (d, None),
    ]
    portal.query("UPDATE core.period SET status = 'locked' RETURNING id")
    with portal.client("analyst") as c:
        assert _set(c, batch_id, d).status_code == 409


def _stored(portal: Portal, table: str, run_id: int) -> dict[str, str | None]:
    return dict(
        portal.query(
            f"SELECT r.device_key, d.name FROM recon.{table} r "  # noqa: S608 - fixed names
            "LEFT JOIN core.distributor d ON d.id = r.distributor_id WHERE r.run_id = :r",
            r=run_id,
        )
    )


@pytest.fixture
def two_distributors(portal: Portal, tmp_path: Path) -> dict[str, int]:
    """Two invoices, one AX file for both, and one listing with everyone's units."""
    _open(portal)
    with portal.client("billing_manager") as c:
        ids = {"Kenya": _add(c, "Kenya"), "PNG": _add(c, "PNG")}
    ids["first"] = _confirmed(portal, _invoice(tmp_path / "k.xlsx", ("1", "K1", "Google", 1)))
    ids["second"] = _confirmed(portal, _invoice(tmp_path / "p.xlsx", ("2", "P1", "Google", 1)))
    _confirmed(
        portal, _ax(tmp_path / "ax.xlsx", ("A1", "1", "K1", "SAM"), ("A1", "2", "Z9", "SAM"))
    )
    ids["units"] = _confirmed(
        portal,
        _units(tmp_path / "u.xlsx", "26/11/2026", ("K1", "Active", "X"), ("U1", "Active", "Y")),
    )
    return ids


def test_a_run_stores_each_devices_distributor(
    portal: Portal, two_distributors: dict[str, int]
) -> None:
    ids = two_distributors
    with portal.client("analyst") as c:
        _set(c, ids["first"], ids["Kenya"])
        _set(c, ids["second"], ids["PNG"])
    first = _run(portal)
    # Both invoices name company X, and the AX rows no customer, so nothing is passed on.
    assert _stored(portal, "device_result", first["id"]) == {"K1": "Kenya", "P1": "PNG", "Z9": None}
    assert _stored(portal, "active_unit_finding", first["id"]) == {"U1": None}

    # A change counts from the next run; the finished one keeps what it stored.
    with portal.client("analyst") as c:
        _set(c, ids["second"], None)
        _set(c, ids["units"], ids["PNG"])
    second = _run(portal, "again")
    assert _stored(portal, "device_result", second["id"]) == {"K1": "Kenya", "P1": None, "Z9": None}
    assert _stored(portal, "active_unit_finding", second["id"]) == {"U1": "PNG"}
    assert _stored(portal, "device_result", first["id"])["P1"] == "PNG"
    assert first["totals"] == second["totals"]


def test_of_two_listings_the_newer_report_that_has_the_unit_decides(
    portal: Portal, two_distributors: dict[str, int], tmp_path: Path
) -> None:
    ids = two_distributors
    older = _confirmed(
        portal,
        _units(tmp_path / "o.xlsx", "25/11/2026", ("U1", "Active", "Y"), ("U2", "Active", "Y")),
    )
    with portal.client("analyst") as c:
        _set(c, ids["units"], ids["PNG"])
        _set(c, older, ids["Kenya"])
    run = _run(portal)
    assert _stored(portal, "active_unit_finding", run["id"]) == {"U1": "PNG", "U2": "Kenya"}
