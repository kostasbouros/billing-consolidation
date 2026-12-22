"""Dashboards API (phase-6 spec, plan 6.6, ADR 0006): catalogue, dashboards, copy, reset, shares."""

import pytest

from tests.api.portal import Portal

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
