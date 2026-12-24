"""Products and statuses set by hand on many devices. The runs are those of test_cases_api:
November D1 matched, D2 and D3 unexplained; December D2 and D4 unexplained, D3 matched."""

from typing import Any

import pytest

from app.api.v1.device_marks import MARK_MAX
from tests.api.portal import Portal
from tests.api.test_cases_api import DEC, DEC_FIRST, NOV, NOV_DEVICES, _publish
from tests.api.test_compare_history import _run

URL = "/api/v1/device-marks"


@pytest.fixture
def runs(portal: Portal) -> tuple[int, int]:
    """November published, December not yet; products 'WITH U CAR' (two spellings) and 'SFM'."""
    nov = _run(portal, NOV, NOV_DEVICES, {})
    _publish(portal, nov)
    dec = _run(portal, DEC, DEC_FIRST, {})
    for status, products in (
        ("ready", ["WITH U CAR", "WITH U CAR", "with u  car ", "SFM", " "]),
        ("needs_review", ["NOT CONFIRMED"]),
    ):
        ((batch,),) = portal.query(
            "INSERT INTO staging.import_batch (source_type, period, original_filename, sha256,"
            " size_bytes, status) VALUES ('ax', :p, 'x.xlsx', :s, 1, :s) RETURNING id",
            p=NOV,
            s=status,
        )
        for n, product in enumerate(products):
            portal.query(
                "INSERT INTO staging.ax_agreement_line (batch_id, source_row, ax_entity, product)"
                " VALUES (:b, :n, '41', :p) RETURNING id",
                b=batch,
                n=n,
                p=product,
            )
    return nov, dec


def _mark(portal: Portal, keys: list[str], expect: int = 201, **change: Any) -> dict[str, Any]:
    with portal.client("analyst") as c:
        response = c.post(URL, json={"device_keys": keys, **change})
    assert response.status_code == expect, response.text
    body: dict[str, Any] = response.json()
    return body


def _undo(portal: Portal, batch_id: int, expect: int = 200) -> dict[str, Any]:
    with portal.client("analyst") as c:
        response = c.post(f"{URL}/{batch_id}/undo")
    assert response.status_code == expect, response.text
    body: dict[str, Any] = response.json()
    return body


def _shown(portal: Portal, run_id: int, role: str = "analyst") -> dict[str, Any]:
    with portal.client(role) as c:
        items = c.get(f"/api/v1/runs/{run_id}/devices").json()["items"]
    return {
        d["device_key"]: d["mark"] and (d["mark"]["product"], d["mark"]["status"]) for d in items
    }


def _states(portal: Portal) -> dict[str, tuple[str, str | None]]:
    rows = portal.query("SELECT subject_key, state, resolution_code FROM core.review_case")
    return {key: (state, code) for key, state, code in rows}


def test_products_are_those_of_confirmed_files_each_once(
    portal: Portal, runs: tuple[int, int]
) -> None:
    with portal.client("analyst") as c:
        assert c.get(f"{URL}/products").json() == ["SFM", "WITH U CAR"]


def test_a_product_and_status_go_on_every_device_and_resolve_its_open_case(
    portal: Portal, runs: tuple[int, int]
) -> None:
    done = _mark(
        portal, ["D1", "D2", "D2"], product="WITH U CAR", status="not_billable", note="By phone"
    )
    assert (done["devices"], done["cases"]) == (2, 1)
    both = ("WITH U CAR", "not_billable")
    assert _shown(portal, runs[0]) == {"D1": both, "D2": both, "D3": None}
    # The label stays with the device in another month's run.
    assert _shown(portal, runs[1]) == {"D2": both, "D3": None, "D4": None}
    assert _states(portal) == {"D2": ("resolved", "not_billable"), "D3": ("open", None)}


def test_a_label_changes_no_outcome_and_no_count(portal: Portal, runs: tuple[int, int]) -> None:
    def figures() -> list[Any]:
        with portal.client("analyst") as c:
            urls = ("products", "unexplained", "customers")
            answers = [c.get(f"/api/v1/runs/{runs[0]}/{u}").json() for u in urls]
            devices = c.get(f"/api/v1/runs/{runs[0]}/devices").json()["items"]
        return [*answers, [(d["device_key"], d["outcome"], d["product_info"]) for d in devices]]

    before = figures()
    _mark(portal, ["D2", "D3"], product="SFM", status="terminated")
    assert figures() == before


def test_only_the_fields_sent_change_and_null_clears(portal: Portal, runs: tuple[int, int]) -> None:
    _mark(portal, ["D2"], product="SFM", status="other")
    _mark(portal, ["D2", "D3"], product="WITH U CAR")
    assert _shown(portal, runs[0])["D2"] == ("WITH U CAR", "other")
    assert _shown(portal, runs[0])["D3"] == ("WITH U CAR", None)
    _mark(portal, ["D2", "D3"], product=None)
    assert _shown(portal, runs[0]) == {"D1": None, "D2": (None, "other"), "D3": None}


def test_undo_brings_back_the_mark_before_and_the_case(
    portal: Portal, runs: tuple[int, int]
) -> None:
    _mark(portal, ["D2"], product="SFM")
    with portal.client("analyst") as c:
        case_id = c.get("/api/v1/cases", params={"subject_key": "D2"}).json()["items"][0]["id"]
        c.patch(f"/api/v1/cases/{case_id}", json={"state": "investigating"})
    second = _mark(portal, ["D2", "D3"], product="WITH U CAR", status="duplicate")
    assert _undo(portal, second["batch_id"]) == {"devices": 2, "cases": 2}
    assert _shown(portal, runs[0]) == {"D1": None, "D2": ("SFM", None), "D3": None}
    assert _states(portal) == {"D2": ("investigating", None), "D3": ("open", None)}
    _undo(portal, second["batch_id"], expect=404)


def test_undo_is_refused_once_something_changed(portal: Portal, runs: tuple[int, int]) -> None:
    first = _mark(portal, ["D2", "D3"], product="SFM")
    _mark(portal, ["D3"], product="WITH U CAR")
    _undo(portal, first["batch_id"], expect=409)  # D3 was marked again
    closing = _mark(portal, ["D2"], status="other")
    with portal.client("analyst") as c:
        case_id = c.get("/api/v1/cases", params={"subject_key": "D2"}).json()["items"][0]["id"]
        c.patch(f"/api/v1/cases/{case_id}", json={"state": "open"})
        c.patch(
            f"/api/v1/cases/{case_id}", json={"state": "resolved", "resolution_code": "duplicate"}
        )
    _undo(portal, closing["batch_id"], expect=409)  # a person reopened and resolved it
    assert _states(portal)["D2"] == ("resolved", "duplicate")


def test_undo_is_refused_when_a_later_month_opened_a_new_case(
    portal: Portal, runs: tuple[int, int]
) -> None:
    done = _mark(portal, ["D2"], status="other")
    _publish(portal, runs[1])  # D2 is still unexplained in December
    _undo(portal, done["batch_id"], expect=409)
    assert _shown(portal, runs[1])["D2"] == (None, "other")


def test_a_bad_request_changes_nothing(portal: Portal, runs: tuple[int, int]) -> None:
    _mark(portal, ["D2", "NOPE"], expect=422, status="other")
    _mark(portal, ["D2"], expect=422, product="NOT CONFIRMED", status="other")
    _mark(portal, ["D2"], expect=422, note="only a note")
    _mark(portal, [f"X{n}" for n in range(MARK_MAX + 1)], expect=422, status="other")
    _mark(portal, [], expect=422, status="other")
    assert _shown(portal, runs[0]) == {"D1": None, "D2": None, "D3": None}
    assert _states(portal)["D2"] == ("open", None)


def test_the_note_and_the_name_need_cases_read(portal: Portal, runs: tuple[int, int]) -> None:
    _mark(portal, ["D2"], product="SFM", note="Asked the reseller")
    seen = {}
    for role in ("viewer", "auditor"):
        with portal.client(role) as c:
            items = c.get(f"/api/v1/runs/{runs[0]}/devices").json()["items"]
        (seen[role],) = [d["mark"] for d in items if d["device_key"] == "D2"]
    assert (seen["viewer"]["product"], seen["viewer"]["note"], seen["viewer"]["by"]) == (
        "SFM",
        None,
        None,
    )
    assert seen["auditor"]["note"] == "Asked the reseller"
    assert seen["auditor"]["by"]


def test_the_audit_log_has_counts_and_neither_devices_nor_the_note(
    portal: Portal, runs: tuple[int, int]
) -> None:
    done = _mark(portal, ["D2", "D3"], product="SFM", status="other", note="Secret remark")
    row = portal.audit()[-1]
    assert row["action"] == "device.mark"
    assert row["after"] == {"product": "SFM", "status": "other", "devices": 2, "cases": 2}
    _undo(portal, done["batch_id"])
    assert portal.audit()[-1]["action"] == "device.mark_undo"
    assert "D2" not in str(portal.audit()[-2:])


def test_marks_go_when_their_device_is_in_no_run(portal: Portal, runs: tuple[int, int]) -> None:
    from tests.api.test_retention import PURGED_ON, _purge

    _mark(portal, ["D1", "D2"], product="SFM")  # D1 is in November only, which is purged
    # A fresh mark stays: a month removed by hand may be about to be loaded again.
    assert _purge(portal, PURGED_ON)["marks"] == 0
    portal.query("UPDATE core.device_mark SET created_at = '2026-11-15' RETURNING id")
    assert _purge(portal, PURGED_ON)["marks"] == 1
    assert portal.query("SELECT device_key FROM core.device_mark") == [("D2",)]
