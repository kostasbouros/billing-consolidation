"""GET /trends (Phase 4 spec): the period_kpi series, one point per month."""

from datetime import date

from tests.api.portal import Portal


def _kpi(portal: Portal, month: str, td_units: int, run: bool = False) -> None:
    period = date.fromisoformat(month)
    run_id = None
    if run:
        portal.query("INSERT INTO core.period (period) VALUES (:p) RETURNING id", p=period)
        ((run_id,),) = portal.query(
            "INSERT INTO recon.recon_run (period, status, engine_version)"
            " VALUES (:p, 'published', '1') RETURNING id",
            p=period,
        )
    portal.query(
        "INSERT INTO recon.period_kpi (period, run_id, td_units, match_pct)"
        " VALUES (:p, :r, :t, 61.5) RETURNING id",
        p=period,
        r=run_id,
        t=td_units,
    )


def test_months_come_in_order_and_a_missing_month_is_absent(portal: Portal) -> None:
    _kpi(portal, "2026-11-01", 300, run=True)
    _kpi(portal, "2026-08-01", 100)
    _kpi(portal, "2026-09-01", 200)
    _kpi(portal, "2027-01-01", 400)
    with portal.client("viewer") as c:
        points = c.get("/api/v1/trends?from=2026-08&to=2026-12").json()
        everything = c.get("/api/v1/trends").json()
        assert c.get("/api/v1/trends?from=2026-12&to=2026-11").status_code == 422
        assert c.get("/api/v1/trends?from=2026-13").status_code == 422
    assert [(p["period"], p["td_units"], p["history_loaded"]) for p in points] == [
        ("2026-08", 100, True),
        ("2026-09", 200, True),
        ("2026-11", 300, False),
    ]
    assert points[2]["run_id"] is not None
    assert points[0]["match_pct"] == 61.5
    assert points[0]["ax_units"] is None
    assert [p["period"] for p in everything] == ["2026-08", "2026-09", "2026-11", "2027-01"]
