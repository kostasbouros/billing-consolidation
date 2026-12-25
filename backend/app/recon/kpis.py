"""Headline counts of a run for period_kpi: the dash_history.csv columns of monthly_recon.py,
mapped onto the engine's outcomes (Phase 4 spec, open risks), plus ended lines and match %.

Old name -> new meaning: matched = matched_id; td_only = unexplained; name_matched =
matched_vehicle on the 3DT side; templates = template. Counts of "the 3DT side" are over
devices on the invoice, without the Inactive ones that AX does not bill (ADR 0015).
"""

from collections import Counter
from collections.abc import Sequence

from app.imports.ax import AxLine
from app.imports.keys import device_key
from app.recon.engine import CHARGE, Outcome, Reconciliation
from app.recon.period import is_active_in

# Review reasons of step 5 that name a vehicle on the other side.
TD_VEHICLE_REASONS = {
    "vehicle_on_ax_only_serial",
    "vehicle_on_other_serial",
    "vehicle_on_line_without_serial",
}
AX_VEHICLE_REASON = "vehicle_on_other_3dt_device"
GAP_FLAGS = {"3dt_bills_more", "ax_bills_more", "same_count_different_units"}


def kpis(
    result: Reconciliation, ax_lines: Sequence[AxLine], silent_unit_days: int
) -> dict[str, int | float]:
    td = [d for d in result.devices if d.counted]
    on_td = Counter(d.outcome for d in td)
    unexplained = [d for d in td if d.outcome is Outcome.UNEXPLAINED]
    ax_only = [d for d in result.devices if d.outcome is Outcome.AX_ONLY]
    flags = Counter(c.flag for c in result.customers)
    period = result.period
    no_serial = sum(
        1
        for line in ax_lines
        if line.line_property == CHARGE
        and not device_key(line.serial or "")
        and is_active_in(period, line.service_start, line.service_end)
    )
    matched = on_td[Outcome.MATCHED_ID] + on_td[Outcome.MATCHED_VEHICLE]
    return {
        "td_units": len(td),
        "ax_units": sum(d.on_ax for d in result.devices),
        "matched": on_td[Outcome.MATCHED_ID],
        "td_only": len(unexplained),
        "ax_only": len(ax_only),
        "routes": on_td[Outcome.ROUTES],
        "templates": on_td[Outcome.TEMPLATE],
        "standby": on_td[Outcome.STANDBY],
        "once": on_td[Outcome.ONCE],
        # On either side; those on the invoice stay in td_units.
        "own_category": sum(d.outcome is Outcome.OWN_CATEGORY for d in result.devices),
        "name_matched": on_td[Outcome.MATCHED_VEHICLE],
        "ended_line_still_invoiced": on_td[Outcome.ENDED_LINE_STILL_INVOICED],
        "probable_swaps": sum(d.probable_swap for d in result.devices),
        "td_only_name_match": sum(d.review_reason in TD_VEHICLE_REASONS for d in unexplained),
        "ax_only_name_match": sum(d.review_reason == AX_VEHICLE_REASON for d in ax_only),
        "td_only_silent_90d": sum(
            d.last_data_days is not None and d.last_data_days > silent_unit_days
            for d in unexplained
        ),
        "ax_vehicles_without_serial": no_serial,
        "customers_ok": flags["ok"],
        "customers_gap": sum(n for flag, n in flags.items() if flag in GAP_FLAGS),
        "customers_routes": flags["routes"],
        # Owner's choice (2026-12-21): matched by ID or vehicle over 3DT devices.
        "match_pct": round(100 * matched / len(td), 2) if td else 0.0,
    }
