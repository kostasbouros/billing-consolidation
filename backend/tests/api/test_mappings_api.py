"""Mapping queue (plan 6.4, phase-7 spec): 3DT companies without an AX customer.

Hand-built published run (2026-11):
  T1 unexplained  company 'Acme Ltd'  unit 'ABC1234'         no AX customer
  T2 unexplained  company 'Acme Ltd'  unit 'XYZ9876 (old)'   no AX customer
  T3 unexplained  company 'Beta'      no unit name           no AX customer
  T4 matched_id   company 'Gamma'     AX C1 'GAMMA SA'
  A1 ax_only      vehicle 'ABC 1234'  AX C2 'ACME LIMITED'
  A2 ax_only      vehicle 'XYZ-9876'  AX C3 'OTHER CO'
  A3 ax_only      vehicle 'QQQ1111'   AX C4 'ACME LTD'
Worked out by hand: the queue is Acme Ltd (2 devices), then Beta (1); Gamma has its AX customer.
Acme Ltd shares one vehicle with C2 (ABC1234) and one with C3 (XYZ9876, the bracket dropped as
in engine step 5), none with C4. Name similarity (difflib ratio, upper-cased): C4 'ACME LTD'
1.0; C2 'ACME LIMITED' 0.8 (8 matching characters of 8 + 12). So the order is C2, C3 (shared
vehicles, then similarity), then C4 (similar name only).
"""

from datetime import date
from typing import Any

from fastapi.testclient import TestClient

from tests.api.portal import Portal
from tests.api.test_run_job import _started

NOV = date(2026, 11, 1)
DEVICES: list[dict[str, Any]] = [
    {"k": "T1", "o": "unexplained", "co": "Acme Ltd", "un": "ABC1234", "c": "Acme Ltd"},
    {"k": "T2", "o": "unexplained", "co": "Acme Ltd", "un": "XYZ9876 (old)", "c": "Acme Ltd"},
    {"k": "T3", "o": "unexplained", "co": "Beta", "un": None, "c": "Beta"},
    {"k": "T4", "o": "matched_id", "co": "Gamma", "c": "C1", "code": "C1", "name": "GAMMA SA"},
    {"k": "A1", "o": "ax_only", "veh": "ABC 1234", "c": "C2", "code": "C2", "name": "ACME LIMITED"},
    {"k": "A2", "o": "ax_only", "veh": "XYZ-9876", "c": "C3", "code": "C3", "name": "OTHER CO"},
    {"k": "A3", "o": "ax_only", "veh": "QQQ1111", "c": "C4", "code": "C4", "name": "ACME LTD"},
]


def _hand_built_run(portal: Portal) -> int:
    portal.query("INSERT INTO core.period (period) VALUES (:p) RETURNING id", p=NOV)
    ((run_id,),) = portal.query(
        "INSERT INTO recon.recon_run (period, status, engine_version, integrity_ok)"
        " VALUES (:p, 'published', '1', true) RETURNING id",
        p=NOV,
    )
    for d in DEVICES:
        portal.query(
            "INSERT INTO recon.device_result (run_id, device_key, outcome, on_invoice, on_ax,"
            " customer_key, customer_from_ax, td_company, td_unit_name, ax_vehicle,"
            " ax_billing_customer_code, ax_billing_customer_name)"
            " VALUES (:r, :k, :o, :inv, :ax, :c, :from_ax, :co, :un, :veh, :code, :name)"
            " RETURNING id",
            r=run_id,
            k=d["k"],
            o=d["o"],
            inv=d["o"] != "ax_only",
            ax=d["o"] != "unexplained",
            c=d["c"],
            from_ax="code" in d,
            co=d.get("co"),
            un=d.get("un"),
            veh=d.get("veh"),
            code=d.get("code"),
            name=d.get("name"),
        )
    return int(run_id)


def _queue(c: TestClient) -> list[dict[str, Any]]:
    response = c.get("/api/v1/customer-aliases/unmapped")
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def _bulk(c: TestClient, *items: tuple[str, str | None]) -> Any:
    body = {"items": [{"company": co, "ax_billing_code": code} for co, code in items]}
    return c.post("/api/v1/customer-aliases/bulk", json=body)


def test_the_queue_lists_companies_without_an_ax_customer_with_ranked_suggestions(
    portal: Portal,
) -> None:
    _hand_built_run(portal)
    with portal.client("analyst") as c:
        queue = _queue(c)
    assert [(q["company"], q["devices"]) for q in queue] == [("Acme Ltd", 2), ("Beta", 1)]
    acme = queue[0]["suggestions"]
    assert [s["ax_billing_code"] for s in acme] == ["C2", "C3", "C4"]
    assert [s["shared_vehicles"] for s in acme] == [1, 1, 0]
    assert acme[0]["name"] == "ACME LIMITED"
    assert round(acme[0]["similarity"], 2) == 0.8
    assert acme[2]["similarity"] == 1.0


def test_confirming_takes_a_company_off_the_queue_and_clearing_brings_it_back(
    portal: Portal,
) -> None:
    _hand_built_run(portal)
    with portal.client("analyst") as c:
        assert _bulk(c, ("Acme Ltd", "C4")).json() == {"confirmed": 1, "cleared": 0}
        assert [q["company"] for q in _queue(c)] == ["Beta"]
        confirmed = c.get("/api/v1/customer-aliases").json()["items"]
        assert [(m["company"], m["ax_billing_code"], m["customer_name"]) for m in confirmed] == [
            ("Acme Ltd", "C4", "ACME LTD")
        ]
        assert confirmed[0]["confirmed_by"] == portal.user_ids["analyst"]
        # The key is trimmed, upper-cased, single-spaced: a differently written name clears it.
        assert _bulk(c, ("  acme   ltd ", None)).json() == {"confirmed": 0, "cleared": 1}
        assert [q["company"] for q in _queue(c)] == ["Acme Ltd", "Beta"]
    customers = portal.query("SELECT ax_billing_code, name FROM core.customer")
    assert [tuple(r) for r in customers] == [("C4", "ACME LTD")]
    bulk = [a for a in portal.audit() if a["action"] == "mapping.bulk"]
    assert [a["after"] for a in bulk] == [
        {"confirmed": 1, "cleared": 0},
        {"confirmed": 0, "cleared": 1},
    ]
    assert "Acme" not in repr(bulk)


def test_a_code_the_published_run_does_not_know_is_refused(portal: Portal) -> None:
    _hand_built_run(portal)
    with portal.client("analyst") as c:
        assert _bulk(c, ("Acme Ltd", "C99")).status_code == 422
    assert portal.query("SELECT count(*) FROM core.customer_alias")[0][0] == 0


def test_the_next_run_rolls_a_mapped_companys_devices_up_to_its_customer(
    portal: Portal,
) -> None:
    first = _started(portal)
    assert portal.run_jobs() == 1
    with portal.client("billing_manager") as c:
        assert c.post(f"/api/v1/runs/{first}/publish").status_code == 200
        company, code = _a_company_and_another_code(portal, first)
        assert _bulk(c, (company, code)).status_code == 200
        second = c.post("/api/v1/runs", json={"period": "2026-11"}).json()["run_id"]
    assert portal.run_jobs() == 1
    rows = portal.query(
        "SELECT customer_key, customer_from_ax FROM recon.device_result"
        " WHERE run_id = :r AND td_company = :co AND NOT on_ax",
        r=second,
        co=company,
    )
    assert rows and all(tuple(r) == (code, True) for r in rows)
    before = portal.query(
        "SELECT outcome, count(*) FROM recon.device_result WHERE run_id = :r GROUP BY outcome"
        " ORDER BY outcome",
        r=first,
    )
    after = portal.query(
        "SELECT outcome, count(*) FROM recon.device_result WHERE run_id = :r GROUP BY outcome"
        " ORDER BY outcome",
        r=second,
    )
    assert after == before  # a mapping moves customers, never outcomes


def _a_company_and_another_code(portal: Portal, run_id: int) -> tuple[str, str]:
    """Any queued company of the fixture run, and an AX code it is not rolled up to."""
    ((company,),) = portal.query(
        "SELECT td_company FROM recon.device_result WHERE run_id = :r AND NOT customer_from_ax"
        " AND td_company IS NOT NULL ORDER BY td_company LIMIT 1",
        r=run_id,
    )
    ((code,),) = portal.query(
        "SELECT min(ax_billing_customer_code) FROM recon.device_result WHERE run_id = :r",
        r=run_id,
    )
    return str(company), str(code)
