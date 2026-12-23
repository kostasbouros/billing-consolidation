"""The restore drill's totals (Phase 8 spec): what it compares before and after a restore."""

import asyncio

from app.run_totals import published_totals
from tests.api.portal import Portal
from tests.api.test_retention import _published_month


def test_published_totals_count_the_rows_and_carry_the_kpis(portal: Portal) -> None:
    _published_month(portal)

    out = asyncio.run(published_totals(portal.sm))

    assert list(out) == ["2026-11"]
    month = out["2026-11"]
    # Rows counted from device_result agree with the totals the run stored.
    assert month["device_rows"] == month["totals"]["outcomes"]
    assert month["kpi"]["td_units"] == "169"  # tests/fixtures/EXPECTED.md, Phase 4
    assert month["customer_rows"] == month["totals"]["customers"]


def test_an_unpublished_run_is_left_out(portal: Portal) -> None:
    from tests.api.test_publish_lock_api import _ran

    _ran(portal)
    assert asyncio.run(published_totals(portal.sm)) == {}
