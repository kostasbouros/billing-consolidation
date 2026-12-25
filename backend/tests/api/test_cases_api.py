"""Review cases (phase-7 spec, plan 4.4): opened on publish, kept across months.

Hand-built runs:
  November           December (first run)   December (second run)
  D1 matched_id      D2 unexplained         D2 unexplained
  D2 unexplained     D3 matched_id          D4 matched_id
  D3 unexplained     D4 unexplained
Worked out by hand: after publishing November and the first December run, D2 has one case
with two months, D3 one case with November, D4 one case with December, D1 none. Publishing
the second December run instead: D2 keeps two months, D4's untouched case (made by the
replaced run, nothing done to it, no other month) is gone, D3 is unchanged.
"""

from datetime import date
from typing import Any

from tests.api.portal import Portal
from tests.api.test_compare_history import _run

NOV, DEC = date(2026, 11, 1), date(2026, 12, 1)
NOV_DEVICES = [("D1", "matched_id", "C1"), ("D2", "unexplained", "C1")]
NOV_DEVICES += [("D3", "unexplained", "C2")]
DEC_FIRST = [("D2", "unexplained", "C1"), ("D3", "matched_id", "C2"), ("D4", "unexplained", "C3")]
DEC_SECOND = [("D2", "unexplained", "C1"), ("D4", "matched_id", "C3")]


def _cases(portal: Portal) -> dict[str, list[Any]]:
    rows = portal.query(
        "SELECT c.subject_key, p.period FROM core.review_case c"
        " LEFT JOIN core.review_case_period p ON p.case_id = c.id"
        " WHERE c.subject_type = 'device' ORDER BY c.subject_key, p.period"
    )
    cases: dict[str, list[Any]] = {}
    for key, period in rows:
        cases.setdefault(key, []).append(period)
    return cases


def _publish(portal: Portal, run_id: int) -> None:
    with portal.client("billing_manager") as c:
        assert c.post(f"/api/v1/runs/{run_id}/publish").status_code == 200


def test_publishing_opens_one_case_per_unexplained_device_and_links_each_month(
    portal: Portal,
) -> None:
    _publish(portal, _run(portal, NOV, NOV_DEVICES, {}))
    _publish(portal, _run(portal, DEC, DEC_FIRST, {}))
    assert _cases(portal) == {"D2": [NOV, DEC], "D3": [NOV], "D4": [DEC]}
    events = portal.query(
        "SELECT c.subject_key, e.from_state, e.to_state FROM core.case_event e"
        " JOIN core.review_case c ON c.id = e.case_id ORDER BY c.subject_key"
    )
    assert [tuple(e) for e in events] == [
        ("D2", None, "open"),
        ("D3", None, "open"),
        ("D4", None, "open"),
    ]
    opened = portal.query(
        "SELECT subject_key, opened_in_period FROM core.review_case ORDER BY subject_key"
    )
    assert [tuple(o) for o in opened] == [("D2", NOV), ("D3", NOV), ("D4", DEC)]


def test_republishing_a_month_replaces_its_links_and_makes_no_second_case(
    portal: Portal,
) -> None:
    _publish(portal, _run(portal, NOV, NOV_DEVICES, {}))
    _publish(portal, _run(portal, DEC, DEC_FIRST, {}))
    second = _run(portal, DEC, DEC_SECOND, {})
    _publish(portal, second)
    assert _cases(portal) == {"D2": [NOV, DEC], "D3": [NOV]}
    ((run_id,),) = portal.query(
        "SELECT p.run_id FROM core.review_case_period p JOIN core.review_case c"
        " ON c.id = p.case_id WHERE c.subject_key = 'D2' AND p.period = :p",
        p=DEC,
    )
    assert run_id == second


def _case_id(portal: Portal, key: str) -> int:
    ((case_id,),) = portal.query(
        "SELECT id FROM core.review_case WHERE subject_key = :k AND state IN ('open',"
        " 'investigating')",
        k=key,
    )
    return int(case_id)


def _two_months(portal: Portal) -> None:
    _publish(portal, _run(portal, NOV, NOV_DEVICES, {}))
    _publish(portal, _run(portal, DEC, DEC_FIRST, {}))


def test_a_case_shows_its_months_notes_and_events(portal: Portal) -> None:
    _two_months(portal)
    d2 = _case_id(portal, "D2")
    with portal.client("analyst") as c:
        listed = c.get("/api/v1/cases", params={"state": "open"}).json()
        assert [x["subject_key"] for x in listed["items"]] == ["D2", "D3", "D4"]
        assert listed["items"][0]["periods"] == ["2026-11-01", "2026-12-01"]
        note = c.post(f"/api/v1/cases/{d2}/notes", json={"body": "Asked the reseller"})
        assert note.status_code == 201
        detail = c.get(f"/api/v1/cases/{d2}").json()
    assert [p["period"] for p in detail["history"]] == ["2026-11-01", "2026-12-01"]
    assert [n["body"] for n in detail["notes"]] == ["Asked the reseller"]
    assert detail["notes"][0]["author_id"] == portal.user_ids["analyst"]
    assert [(e["from_state"], e["to_state"]) for e in detail["events"]] == [(None, "open")]


def test_the_case_list_filters_by_period_and_subject(portal: Portal) -> None:
    _two_months(portal)
    with portal.client("auditor") as c:
        dec = c.get("/api/v1/cases", params={"period": "2026-12"}).json()["items"]
        one = c.get("/api/v1/cases", params={"subject_key": "D3"}).json()["items"]
    assert [x["subject_key"] for x in dec] == ["D2", "D4"]
    assert [x["subject_key"] for x in one] == ["D3"]


def test_state_changes_follow_the_workflow(portal: Portal) -> None:
    _two_months(portal)
    d2 = _case_id(portal, "D2")
    with portal.client("analyst") as c:
        url = f"/api/v1/cases/{d2}"
        assert c.patch(url, json={"state": "investigating"}).status_code == 200
        assert c.patch(url, json={"state": "resolved"}).status_code == 422  # no reason code
        done = c.patch(url, json={"state": "resolved", "resolution_code": "billed_in_ax"})
        assert done.status_code == 200
        assert done.json()["resolution_code"] == "billed_in_ax"
        assert c.patch(url, json={"state": "investigating"}).status_code == 409
        reopened = c.patch(url, json={"state": "open"}).json()
        assert (reopened["state"], reopened["resolution_code"]) == ("open", None)
        events = c.get(url).json()["events"]
    assert [(e["from_state"], e["to_state"]) for e in events] == [
        (None, "open"),
        ("open", "investigating"),
        ("investigating", "resolved"),
        ("resolved", "open"),
    ]
    assert all(e["actor_id"] == portal.user_ids["analyst"] for e in events[1:])


def test_assignee_and_due_date_can_be_set_and_cleared(portal: Portal) -> None:
    _two_months(portal)
    url = f"/api/v1/cases/{_case_id(portal, 'D3')}"
    with portal.client("billing_manager") as c:
        me = portal.user_ids["analyst"]
        set_ = c.patch(url, json={"assignee_id": me, "due_date": "2027-01-15"}).json()
        assert (set_["assignee_id"], set_["due_date"]) == (me, "2027-01-15")
        cleared = c.patch(url, json={"assignee_id": None}).json()
        assert (cleared["assignee_id"], cleared["due_date"]) == (None, "2027-01-15")
        assert c.patch(url, json={"assignee_id": 999999}).status_code == 422


def test_a_second_live_case_for_the_same_subject_is_refused(portal: Portal) -> None:
    _two_months(portal)
    with portal.client("analyst") as c:
        body = {"subject_type": "device", "subject_key": "D2", "period": "2026-12"}
        assert c.post("/api/v1/cases", json=body).status_code == 409
        body = {"subject_type": "customer", "subject_key": "C1", "period": "2026-12"}
        made = c.post("/api/v1/cases", json=body)
        assert made.status_code == 201
        assert made.json()["opened_in_period"] == "2026-12-01"
        body = {"subject_type": "customer", "subject_key": "C9", "period": "2030-01"}
        assert c.post("/api/v1/cases", json=body).status_code == 422  # no such month


def test_bulk_resolve_writes_one_event_per_case_and_one_audit_row(portal: Portal) -> None:
    _two_months(portal)
    ids = [_case_id(portal, "D2"), _case_id(portal, "D3")]
    with portal.client("analyst") as c:
        body = {"ids": ids, "state": "resolved"}
        assert c.post("/api/v1/cases/bulk", json=body).status_code == 422
        body["resolution_code"] = "not_billable"
        done = c.post("/api/v1/cases/bulk", json=body)
    assert done.status_code == 200
    assert done.json() == {"updated": 2}
    events = portal.query("SELECT count(*) FROM core.case_event WHERE to_state = 'resolved'")
    assert events[0][0] == 2
    bulk = [a for a in portal.audit() if a["action"] == "case.bulk"]
    assert len(bulk) == 1
    assert bulk[0]["after"] == {
        "ids": sorted(ids),
        "state": "resolved",
        "resolution_code": "not_billable",
    }


def test_bulk_refuses_the_whole_batch_if_one_change_is_not_allowed(portal: Portal) -> None:
    _two_months(portal)
    d2, d3 = _case_id(portal, "D2"), _case_id(portal, "D3")
    with portal.client("analyst") as c:
        c.patch(f"/api/v1/cases/{d3}", json={"state": "resolved", "resolution_code": "other"})
        done = c.post("/api/v1/cases/bulk", json={"ids": [d2, d3], "state": "investigating"})
        assert done.status_code == 409
        assert c.get(f"/api/v1/cases/{d2}").json()["state"] == "open"


def test_audit_rows_carry_no_device_key_and_no_note_text(portal: Portal) -> None:
    _two_months(portal)
    d2 = _case_id(portal, "D2")
    with portal.client("analyst") as c:
        c.post(f"/api/v1/cases/{d2}/notes", json={"body": "secret words"})
        c.patch(f"/api/v1/cases/{d2}", json={"state": "investigating"})
    rows = [a for a in portal.audit() if a["entity"] in {"case", "case_note"}]
    assert {a["action"] for a in rows} == {"case.note", "case.update"}
    text = repr(rows)
    assert "D2" not in text
    assert "secret words" not in text


DESCRIBED = {
    "td_company",
    "td_unit_name",
    "td_invoice_no",
    "ax_billing_customer_code",
    "ax_billing_customer_name",
    "unexplained_group",
}


def _describe(portal: Portal, period: date, key: str, **fields: str) -> None:
    """Fill in a device row of the month's published run, as a run would from the files."""
    assert set(fields) <= DESCRIBED
    sets = ", ".join(f"{f} = :{f}" for f in fields)
    portal.query(
        f"UPDATE recon.device_result SET {sets} WHERE device_key = :k AND run_id ="  # noqa: S608 - names from DESCRIBED
        " (SELECT id FROM recon.recon_run WHERE period = :p AND status = 'published')"
        " RETURNING id",
        k=key,
        p=period,
        **fields,
    )


def test_a_device_case_shows_the_device_as_its_newest_month_saw_it(portal: Portal) -> None:
    _two_months(portal)
    _describe(portal, NOV, "D2", td_company="OLD NAME", td_unit_name="OLD-1")
    _describe(
        portal,
        DEC,
        "D2",
        td_company="ACME FLEET",
        td_unit_name="ABC-1234",
        td_invoice_no="27032",
        ax_billing_customer_code="C1",
        ax_billing_customer_name="ACME SA",
        unexplained_group="company_in_ax",
    )
    d2 = _case_id(portal, "D2")
    with portal.client("analyst") as c:
        listed = {x["subject_key"]: x for x in c.get("/api/v1/cases").json()["items"]}
        detail = c.get(f"/api/v1/cases/{d2}").json()
    assert (listed["D2"]["subject_name"], listed["D2"]["unit_name"]) == ("ACME FLEET", "ABC-1234")
    assert (listed["D4"]["subject_name"], listed["D4"]["unit_name"]) == (None, None)
    assert detail["seen_in_period"] == "2026-12-01"
    device = detail["device"]
    assert device["device_key"] == "D2"
    assert (device["td_company"], device["td_unit_name"]) == ("ACME FLEET", "ABC-1234")
    assert device["td_invoice_no"] == "27032"
    assert device["ax_billing_customer_name"] == "ACME SA"
    assert device["unexplained_group"] == "company_in_ax"


def test_a_customer_case_is_named_from_the_month_it_was_opened_in(portal: Portal) -> None:
    _two_months(portal)
    _describe(portal, DEC, "D2", ax_billing_customer_name="ACME SA")
    with portal.client("analyst") as c:
        made = c.post(
            "/api/v1/cases",
            json={"subject_type": "customer", "subject_key": "C1", "period": "2026-12"},
        )
        assert made.status_code == 201, made.text
        assert made.json()["subject_name"] == "ACME SA"
        detail = c.get(f"/api/v1/cases/{made.json()['id']}").json()
        unknown = c.post(
            "/api/v1/cases",
            json={"subject_type": "device", "subject_key": "ZZ", "period": "2026-12"},
        ).json()
    assert detail["subject_name"] == "ACME SA"
    assert detail["device"] is None
    assert detail["seen_in_period"] == "2026-12-01"
    assert (unknown["subject_name"], unknown["unit_name"]) == (None, None)


INACTIVE = "inactive_not_billed"


def _state(portal: Portal, key: str) -> list[tuple[str, str | None]]:
    rows = portal.query(
        "SELECT state, resolution_code FROM core.review_case WHERE subject_key = :k ORDER BY id",
        k=key,
    )
    return [tuple(r) for r in rows]


def test_an_inactive_unbilled_device_opens_no_case_and_closes_its_old_one(portal: Portal) -> None:
    _publish(portal, _run(portal, NOV, NOV_DEVICES, {}))
    d2 = _case_id(portal, "D2")
    with portal.client("analyst") as c:
        c.post(f"/api/v1/cases/{d2}/notes", json={"body": "Asked the reseller"})
        c.patch(f"/api/v1/cases/{d2}", json={"state": "investigating"})
    december = [("D2", INACTIVE, "C1"), ("D3", "unexplained", "C2"), ("D5", INACTIVE, "C1")]
    _publish(portal, _run(portal, DEC, december, {}))
    assert _state(portal, "D2") == [("resolved", "not_billable")]
    assert _state(portal, "D3") == [("open", None)]
    assert _state(portal, "D5") == []
    with portal.client("analyst") as c:
        detail = c.get(f"/api/v1/cases/{d2}").json()
    assert [(p["period"], p["outcome"]) for p in detail["history"]] == [
        ("2026-11-01", "unexplained"),
        ("2026-12-01", INACTIVE),
    ]
    assert [n["body"] for n in detail["notes"]] == ["Asked the reseller"]
    last = detail["events"][-1]
    assert (last["from_state"], last["to_state"]) == ("investigating", "resolved")
    assert last["actor_id"] == portal.user_ids["billing_manager"]


def test_republishing_the_month_that_closed_a_case_keeps_its_month_and_adds_no_event(
    portal: Portal,
) -> None:
    _publish(portal, _run(portal, NOV, NOV_DEVICES, {}))
    _publish(portal, _run(portal, DEC, [("D2", INACTIVE, "C1")], {}))
    _publish(portal, _run(portal, DEC, [("D2", INACTIVE, "C1")], {}))
    assert _cases(portal)["D2"] == [NOV, DEC]
    ((events,),) = portal.query(
        "SELECT count(*) FROM core.case_event e JOIN core.review_case c ON c.id = e.case_id"
        " WHERE c.subject_key = 'D2'"
    )
    assert events == 2  # opened, closed


def test_an_untouched_case_of_the_replaced_run_goes_when_the_device_is_now_inactive(
    portal: Portal,
) -> None:
    _publish(portal, _run(portal, NOV, NOV_DEVICES, {}))
    _publish(portal, _run(portal, NOV, [("D2", INACTIVE, "C1")], {}))
    assert _state(portal, "D2") == []


def test_an_older_month_does_not_close_a_case_that_a_newer_month_still_needs(
    portal: Portal,
) -> None:
    _publish(portal, _run(portal, NOV, NOV_DEVICES, {}))
    _publish(portal, _run(portal, DEC, DEC_FIRST, {}))
    _publish(portal, _run(portal, NOV, [("D2", INACTIVE, "C1"), ("D3", INACTIVE, "C2")], {}))
    assert _state(portal, "D2") == [("open", None)]
    assert _cases(portal)["D2"] == [NOV, DEC]
    assert _state(portal, "D3") == []


def test_republishing_an_older_month_opens_no_second_case_for_a_device_inactive_since(
    portal: Portal,
) -> None:
    _publish(portal, _run(portal, NOV, NOV_DEVICES, {}))
    _publish(portal, _run(portal, DEC, [("D2", INACTIVE, "C1")], {}))
    # D5 is new in the second November run and had no case before.
    december = [("D2", INACTIVE, "C1"), ("D5", INACTIVE, "C1")]
    _publish(portal, _run(portal, DEC, december, {}))
    _publish(portal, _run(portal, NOV, [*NOV_DEVICES, ("D5", "unexplained", "C1")], {}))
    assert _state(portal, "D2") == [("resolved", "not_billable")]
    assert _cases(portal)["D2"] == [NOV, DEC]
    assert _state(portal, "D5") == []
    assert _state(portal, "D3") == [("open", None)]


def test_republishing_a_month_opens_no_second_case_after_a_person_closed_the_first(
    portal: Portal,
) -> None:
    _publish(portal, _run(portal, NOV, NOV_DEVICES, {}))
    with portal.client("analyst") as c:
        done = {"state": "approved_exception", "resolution_code": "other"}
        assert c.patch(f"/api/v1/cases/{_case_id(portal, 'D2')}", json=done).status_code == 200
    second = _run(portal, NOV, NOV_DEVICES, {})
    _publish(portal, second)
    assert _state(portal, "D2") == [("approved_exception", "other")]
    links = portal.query(
        "SELECT p.period, p.run_id, p.outcome FROM core.review_case_period p"
        " JOIN core.review_case c ON c.id = p.case_id WHERE c.subject_key = 'D2'"
    )
    assert [tuple(x) for x in links] == [(NOV, second, "unexplained")]


def test_a_later_month_still_opens_a_new_case_after_the_first_was_closed(portal: Portal) -> None:
    _publish(portal, _run(portal, NOV, NOV_DEVICES, {}))
    with portal.client("analyst") as c:
        done = {"state": "resolved", "resolution_code": "billed_in_ax"}
        assert c.patch(f"/api/v1/cases/{_case_id(portal, 'D2')}", json=done).status_code == 200
    _publish(portal, _run(portal, DEC, DEC_FIRST, {}))
    assert _state(portal, "D2") == [("resolved", "billed_in_ax"), ("open", None)]


def test_a_device_no_longer_inactive_in_the_republished_month_gets_a_new_case(
    portal: Portal,
) -> None:
    _publish(portal, _run(portal, NOV, NOV_DEVICES, {}))
    _publish(portal, _run(portal, DEC, [("D2", INACTIVE, "C1")], {}))
    _publish(portal, _run(portal, DEC, DEC_FIRST, {}))
    assert _state(portal, "D2") == [("resolved", "not_billable"), ("open", None)]
