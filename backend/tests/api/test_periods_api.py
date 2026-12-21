from tests.api.portal import Portal


def test_a_billing_manager_opens_a_period_and_everyone_can_list_it(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        created = c.post("/api/v1/periods", json={"period": "2026-11"})
        assert created.status_code == 201
        assert created.json() == {"period": "2026-11", "status": "open"}
    with portal.client("viewer") as c:
        assert c.get("/api/v1/periods").json() == [{"period": "2026-11", "status": "open"}]


def test_a_period_is_opened_once(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        assert c.post("/api/v1/periods", json={"period": "2026-11"}).status_code == 201
        again = c.post("/api/v1/periods", json={"period": "2026-11"})
    assert again.status_code == 409
    assert again.headers["content-type"] == "application/problem+json"


def test_a_period_must_be_yyyy_mm(portal: Portal) -> None:
    with portal.client("billing_manager") as c:
        assert c.post("/api/v1/periods", json={"period": "2026-13"}).status_code == 422
        assert c.post("/api/v1/periods", json={"period": "Nov 2026"}).status_code == 422


def test_opening_a_period_needs_periods_create(portal: Portal) -> None:
    with portal.client("analyst") as c:
        assert c.post("/api/v1/periods", json={"period": "2026-11"}).status_code == 403
    with portal.client(None) as c:
        assert c.get("/api/v1/periods").status_code == 401
