"""Run-to-run compare and one device's history (Phase 4 spec), on hand-built runs.

Base run A (2026-11)            Run B (2026-12)
  D1 matched_id  C1               D1 matched_id  C1
  D2 unexplained C1               D2 matched_id  C1
  D3 ax_only     C2               D4 unexplained C3
  D4 routes      C1               D5 unexplained C3
Movement A -> B, worked out by hand: unexplained->matched_id 1 (D2), ax_only->absent 1 (D3),
routes->unexplained 1 (D4), absent->unexplained 1 (D5). D1 does not move.
Customer gaps A: C1 1, C2 -1. B: C1 0, C3 2. Changes: C1 -1, C2 +1 (gone), C3 +2 (new).
"""

from datetime import date
from typing import Any

from tests.api.portal import Portal

A_DEVICES = [("D1", "matched_id", "C1"), ("D2", "unexplained", "C1"), ("D3", "ax_only", "C2")]
A_DEVICES += [("D4", "routes", "C1")]
B_DEVICES = [("D1", "matched_id", "C1"), ("D2", "matched_id", "C1")]
B_DEVICES += [("D4", "unexplained", "C3"), ("D5", "unexplained", "C3")]


def _run(
    portal: Portal,
    period: date,
    devices: list[tuple[str, str, str]],
    gaps: dict[str, int],
    status: str = "succeeded",
) -> int:
    portal.query(
        "INSERT INTO core.period (period) VALUES (:p) ON CONFLICT DO NOTHING RETURNING id", p=period
    )
    ((run_id,),) = portal.query(
        "INSERT INTO recon.recon_run (period, status, engine_version, integrity_ok)"
        " VALUES (:p, :s, '1', true) RETURNING id",
        p=period,
        s=status,
    )
    for key, outcome, customer in devices:
        portal.query(
            "INSERT INTO recon.device_result (run_id, device_key, outcome, on_invoice, on_ax,"
            " customer_key, customer_from_ax, unit_status)"
            " VALUES (:r, :k, :o, true, false, :c, true, 'Active') RETURNING id",
            r=run_id,
            k=key,
            o=outcome,
            c=customer,
        )
    for customer, gap in gaps.items():
        portal.query(
            "INSERT INTO recon.customer_result (run_id, customer_key, customer_from_ax,"
            " td_devices, ax_devices, gap, flag) VALUES (:r, :c, true, 0, 0, :g, 'x') RETURNING id",
            r=run_id,
            c=customer,
            g=gap,
        )
    return int(run_id)


def _two_runs(portal: Portal, status: str = "succeeded") -> tuple[int, int]:
    a = _run(portal, date(2026, 11, 1), A_DEVICES, {"C1": 1, "C2": -1}, status)
    b = _run(portal, date(2026, 12, 1), B_DEVICES, {"C1": 0, "C3": 2}, status)
    return a, b


def _moves(body: dict[str, Any]) -> dict[tuple[str, str], int]:
    return {(m["from_outcome"], m["to_outcome"]): m["devices"] for m in body["devices"]}


def test_device_and_customer_movement_between_two_runs(portal: Portal) -> None:
    a, b = _two_runs(portal)
    with portal.client("analyst") as c:
        response = c.get(f"/api/v1/runs/{b}/compare/{a}")
        assert response.status_code == 200, response.text
        body = response.json()
        listed = c.get(
            f"/api/v1/runs/{b}/compare/{a}/devices?from_outcome=absent&to_outcome=unexplained"
        ).json()
    assert _moves(body) == {
        ("unexplained", "matched_id"): 1,
        ("ax_only", "absent"): 1,
        ("routes", "unexplained"): 1,
        ("absent", "unexplained"): 1,
    }
    gaps = {m["customer_key"]: (m["from_gap"], m["to_gap"], m["change"]) for m in body["customers"]}
    assert gaps == {"C1": (1, 0, -1), "C2": (-1, None, 1), "C3": (None, 2, 2)}
    assert [d["device_key"] for d in listed["items"]] == ["D5"]


def test_comparing_a_run_with_itself_gives_no_movement(portal: Portal) -> None:
    a, _ = _two_runs(portal)
    with portal.client("analyst") as c:
        body = c.get(f"/api/v1/runs/{a}/compare/{a}").json()
    assert body == {"devices": [], "customers": []}


def test_the_transition_list_pages_and_refuses_unknown_outcomes(portal: Portal) -> None:
    a = _run(portal, date(2026, 11, 1), [], {})
    b = _run(portal, date(2026, 12, 1), [(f"K{i:02d}", "ax_only", "C") for i in range(5)], {})
    url = f"/api/v1/runs/{b}/compare/{a}/devices?from_outcome=absent&to_outcome=ax_only&limit=2"
    with portal.client("analyst") as c:
        keys, cursor = [], None
        while True:
            page = c.get(url + (f"&cursor={cursor}" if cursor else "")).json()
            keys += [d["device_key"] for d in page["items"]]
            if (cursor := page["next_cursor"]) is None:
                break
        bad = c.get(f"/api/v1/runs/{b}/compare/{a}/devices?from_outcome=lost&to_outcome=ax_only")
    assert keys == ["K00", "K01", "K02", "K03", "K04"]
    assert bad.status_code == 422


def test_both_runs_must_be_readable(portal: Portal) -> None:
    a, b = _two_runs(portal)
    portal.query("UPDATE recon.recon_run SET status = 'published' WHERE id = :b RETURNING id", b=b)
    with portal.client("viewer") as c:
        assert c.get(f"/api/v1/runs/{b}/compare/{a}").status_code == 404
        assert c.get(f"/api/v1/runs/{a}/compare/{b}").status_code == 404


def test_device_history_lists_published_months_in_order(portal: Portal) -> None:
    a, b = _two_runs(portal, status="published")
    _run(portal, date(2027, 1, 1), [("D2", "ax_only", "C9")], {})  # not published: left out
    with portal.client("viewer") as c:
        response = c.get("/api/v1/devices/%20d%202%20/history")  # " d 2 " -> D2
        assert response.status_code == 200, response.text
        missing = c.get("/api/v1/devices/NOPE/history").json()
    assert [
        (h["period"], h["run_id"], h["outcome"], h["customer_key"]) for h in response.json()
    ] == [
        ("2026-11", a, "unexplained", "C1"),
        ("2026-12", b, "matched_id", "C1"),
    ]
    assert response.json()[0]["unit_status"] == "Active"
    assert missing == []
