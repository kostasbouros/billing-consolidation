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
