"""POST /runs/{id}/filter-values: the customers, companies, products and services of a run, so that
a filter is picked and not typed. Hand values: tests/fixtures/EXPECTED.md."""

import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.portal import Portal
from tests.api.test_publish_lock_api import _publish, _ran
from tests.api.test_results_api import _n


def _values(c: TestClient, run_id: int, dimension: str, search: str = "") -> dict[str, Any]:
    body = {"dimension": dimension, "search": search}
    response = c.post(f"/api/v1/runs/{run_id}/filter-values", json=body)
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


@pytest.fixture
def run_id(portal: Portal) -> int:
    return _ran(portal)


def test_each_value_counts_what_the_grid_shows_for_it(portal: Portal, run_id: int) -> None:
    with portal.client("analyst") as c:
        for dimension in ("customer", "company", "product", "service"):
            got = _values(c, run_id, dimension)
            assert 0 < len(got["values"]) <= 50
            for v in got["values"][:6]:
                assert _n(c, run_id, f"{dimension}={v['key']}") == v["devices"], (dimension, v)
            if dimension != "customer":
                assert _n(c, run_id, f"blank={dimension}") == got["blank"], dimension
        products = {v["key"]: v["devices"] for v in _values(c, run_id, "product")["values"]}
        assert products["SFM"] == 90


def test_a_customer_is_found_by_name_or_key_ignoring_case_and_accents(
    portal: Portal, run_id: int
) -> None:
    changed = portal.query(
        "UPDATE recon.device_result SET ax_billing_customer_name = 'Ήλιος Μεταφορές' "
        "WHERE run_id = :r AND customer_key = '542655552' AND customer_from_ax RETURNING id",
        r=run_id,
    )
    assert changed
    want = {"key": "542655552", "label": "Ήλιος Μεταφορές", "devices": 44}
    with portal.client("analyst") as c:
        for search in ("ηλιος", "ΜΕΤΑΦΟΡΕΣ", "5426555"):
            assert _values(c, run_id, "customer", search)["values"] == [want], search
        assert _values(c, run_id, "customer", "no such customer")["values"] == []


def test_more_says_that_the_list_is_cut_short(portal: Portal, run_id: int) -> None:
    with portal.client("analyst") as c:
        got = _values(c, run_id, "customer")
        assert (len(got["values"]), got["more"]) == (50, True)  # 108 customer rows
        counts = [v["devices"] for v in got["values"]]
        assert counts == sorted(counts, reverse=True)
        assert _values(c, run_id, "product")["more"] is False


def test_an_unpublished_run_stays_hidden_from_a_viewer(portal: Portal, run_id: int) -> None:
    url, body = f"/api/v1/runs/{run_id}/filter-values", {"dimension": "product"}
    with portal.client("viewer") as c:
        assert c.post(url, json=body).status_code == 404
    with portal.client("billing_manager") as c:
        assert _publish(c, run_id).status_code == 200
    with portal.client("viewer") as c:
        assert c.post(url, json=body).status_code == 200


def test_a_fixed_dimension_is_refused_and_no_typed_text_is_logged(
    portal: Portal, run_id: int, caplog: pytest.LogCaptureFixture
) -> None:
    url = f"/api/v1/runs/{run_id}/filter-values"
    with caplog.at_level(logging.INFO), portal.client("analyst") as c:
        assert c.post(url, json={"dimension": "region"}).status_code == 422
        _values(c, run_id, "customer", "Papadopoulos")
    assert "Papadopoulos" not in caplog.text
