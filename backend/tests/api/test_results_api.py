"""Result endpoints of plan 6.3 on the fixture run (Phase 4 spec).

Every expected count is typed by hand from tests/fixtures/EXPECTED.md (Phases 2 and 4), counted
from the raw fixture cells without the engine.
"""

from typing import Any

from fastapi.testclient import TestClient

from tests.api.portal import Portal
from tests.api.test_publish_lock_api import _ran


def _all(c: TestClient, url: str, limit: int = 200) -> list[dict[str, Any]]:
    """Every item of a paged endpoint, following next_cursor."""
    items: list[dict[str, Any]] = []
    cursor = None
    while True:
        sep = "&" if "?" in url else "?"
        page_url = f"{url}{sep}limit={limit}" + (f"&cursor={cursor}" if cursor else "")
        response = c.get(page_url)
        assert response.status_code == 200, response.text
        body = response.json()
        items += body["items"]
        cursor = body["next_cursor"]
        if cursor is None:
            return items


def _n(c: TestClient, run_id: int, query: str) -> int:
    return len(_all(c, f"/api/v1/runs/{run_id}/devices?{query}"))


def test_device_filters_return_the_hand_counted_numbers(portal: Portal) -> None:
    run_id = _ran(portal)
    with portal.client("analyst") as c:
        assert _n(c, run_id, "outcome=matched_id") == 97
        assert _n(c, run_id, "outcome=ax_only") == 12
        assert _n(c, run_id, "outcome=unexplained") == 22
        assert _n(c, run_id, "outcome=inactive_not_billed") == 12
        assert _n(c, run_id, "company=PKEA_BBP") == 24
        assert _n(c, run_id, "customer=542655552") == 44
        assert _n(c, run_id, "product=SFM") == 90
        assert _n(c, run_id, "unit_status=Active") == 136
        assert _n(c, run_id, "unit_status=Inactive") == 28
        assert _n(c, run_id, "unit_status=not_in_listing") == 24
        assert _n(c, run_id, "region=greece") == 169
        assert _n(c, run_id, "region=international") == 0
        assert _n(c, run_id, "probable_swap=true") == 14
        assert _n(c, run_id, "outcome=unexplained&unit_status=Active") == 19  # 10 + 9
        for bad in ("outcome=lost", "region=mars", "unit_status=Gone", "limit=201"):
            assert c.get(f"/api/v1/runs/{run_id}/devices?{bad}").status_code == 422, bad


def test_device_filters_by_service_and_business_line(portal: Portal) -> None:
    run_id = _ran(portal)
    with portal.client("analyst") as c:
        assert _n(c, run_id, "service=Google") == 124  # EXPECTED.md, Phase 4 table
        assert _n(c, run_id, "service=Google&outcome=matched_id") == 70
        assert _n(c, run_id, "service=Nothing") == 0
        b41, b49 = _n(c, run_id, "business_line=41"), _n(c, run_id, "business_line=49")
        assert b41 > 0
        assert b49 > 0
        assert _n(c, run_id, "business_line=50") == 0


def test_device_pages_join_up_with_no_gaps_or_repeats(portal: Portal) -> None:
    run_id = _ran(portal)
    with portal.client("analyst") as c:
        paged = _all(c, f"/api/v1/runs/{run_id}/devices", limit=50)
        whole = _all(c, f"/api/v1/runs/{run_id}/devices")
    keys = [d["device_key"] for d in paged]
    assert len(keys) == 188  # 169 + 116 - 97
    assert len(set(keys)) == 188
    assert keys == [d["device_key"] for d in whole]
    assert not {"cost", "price", "total"} & set(paged[0])


def test_breakdowns(portal: Portal) -> None:
    run_id = _ran(portal)
    base = f"/api/v1/runs/{run_id}"
    with portal.client("analyst") as c:
        kpis = c.get(f"{base}/kpis").json()
        customers = _all(c, f"{base}/customers")
        products = {p["product_info"]: p for p in c.get(f"{base}/products").json()}
        services = {s["service"]: s for s in c.get(f"{base}/services").json()}
        unexplained = c.get(f"{base}/unexplained").json()
        findings = _all(c, f"{base}/active-findings")
        overdue = _all(c, f"{base}/overdue")
        ended = _all(c, f"{base}/ended-lines")

    assert kpis["kpi"]["match_pct"] == 66.88
    assert kpis["td_outcomes"]["unexplained"] == 22
    assert "inactive_not_billed" not in kpis["td_outcomes"]
    assert kpis["outcomes"]["inactive_not_billed"] == 12
    assert len(customers) == 100
    assert sum(1 for row in customers if row["flag"] == "ok") == 64
    assert products["SFM"]["devices"] == 86
    assert sum(products["SFM"]["outcomes"].values()) == 86
    assert {s: v["devices"] for s, v in services.items()} == {
        "Google": 116,
        "Ultimate": 113,
        "SVR": 23,
        "Advanced": 11,
        "Base": 10,
        "Media Enabled": 2,
    }
    assert services["Google"]["outcomes"]["matched_id"] == 70
    matrix = {(u["unexplained_group"], u["unit_status"]): u["devices"] for u in unexplained}
    assert matrix == {
        ("company_in_ax", "Active"): 10,
        ("company_not_in_ax", "Active"): 9,
        ("company_not_in_ax", "not_in_listing"): 3,
    }
    assert [f["finding"] for f in findings] == ["g4s_internal"] * 9
    assert overdue == []
    assert len(ended) == 13
    assert {d["outcome"] for d in ended} == {"ended_line_still_invoiced"}


def test_customers_carry_the_name_from_the_source_file(portal: Portal) -> None:
    # The AX name is column `Πελάτης Τιμολόγησης` of tests/fixtures/ax.xlsx for billing code
    # 542655552, read from the raw cells with openpyxl (one name per code in the fixture).
    run_id = _ran(portal)
    with portal.client("analyst") as c:
        customers = _all(c, f"/api/v1/runs/{run_id}/customers")
    ax = next(r for r in customers if r["customer_key"] == "542655552" and r["customer_from_ax"])
    assert ax["customer_name"] == ("TTOTHON ΒΑΨΒΧΝΜΖΓ & ΙΡΖΤΧΦΥΟΖΗΠ ΒΦΥΥΗΑΟΖΘΡΜΠ ΤΕΜΥΘΗΟΦΛΦΧ ΗΖ")
    # A customer known only from the invoice is keyed by its 3DT company, which is its name.
    td = [r for r in customers if not r["customer_from_ax"]]
    assert td
    assert all(r["customer_name"] == r["customer_key"] for r in td)
    assert all(r["customer_name"] for r in customers)


def test_devices_carry_their_customers_name_even_without_an_ax_line(portal: Portal) -> None:
    # Same hand-read name as above. Some of the 44 devices are unexplained: on no AX line, so
    # only the customer, not the device, has an AX name.
    run_id = _ran(portal)
    with portal.client("analyst") as c:
        rows = _all(c, f"/api/v1/runs/{run_id}/devices?customer=542655552")
    assert len(rows) == 44
    assert any(r["ax_billing_customer_name"] is None for r in rows)
    assert {r["customer_name"] for r in rows} == {
        "TTOTHON ΒΑΨΒΧΝΜΖΓ & ΙΡΖΤΧΦΥΟΖΗΠ ΒΦΥΥΗΑΟΖΘΡΜΠ ΤΕΜΥΘΗΟΦΛΦΧ ΗΖ"
    }


def test_results_of_an_unpublished_run_are_hidden_from_a_viewer(portal: Portal) -> None:
    run_id = _ran(portal)
    with portal.client("viewer") as c:
        for path in ("kpis", "devices", "customers", "products", "ended-lines"):
            assert c.get(f"/api/v1/runs/{run_id}/{path}").status_code == 404, path
    with portal.client("billing_manager") as c:
        assert c.post(f"/api/v1/runs/{run_id}/publish").status_code == 200
    with portal.client("viewer") as c:
        assert c.get(f"/api/v1/runs/{run_id}/kpis").status_code == 200
