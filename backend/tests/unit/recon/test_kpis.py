"""period_kpi counts at their edges; the fixture values are tested through the API."""

from app.recon.engine import DeviceResult, Outcome, Reconciliation, roll_up
from app.recon.kpis import kpis
from tests.unit.recon.rows import NOV, ax


def _unexplained(key: str, days: int | None) -> DeviceResult:
    return DeviceResult(key, Outcome.UNEXPLAINED, on_invoice=True, last_data_days=days)


def test_silent_means_more_than_the_setting_and_unknown_is_not_silent() -> None:
    devices = [_unexplained("A", 90), _unexplained("B", 91), _unexplained("C", None)]
    result = Reconciliation(NOV, devices, customers=roll_up(devices))
    assert kpis(result, [], silent_unit_days=90)["td_only_silent_90d"] == 1


def test_no_3dt_devices_gives_zero_match_and_counts_only_active_lines_without_serial() -> None:
    lines = [ax(None), ax(" "), ax(None, charge="ΜΗ_ΧΡΕΩΣΗ"), ax("S1")]
    result = Reconciliation(NOV, [])
    values = kpis(result, lines, silent_unit_days=90)
    assert values["match_pct"] == 0.0
    assert values["td_units"] == 0
    assert values["ax_vehicles_without_serial"] == 2


def test_inactive_unbilled_devices_are_in_no_figure() -> None:
    devices = [
        DeviceResult("A", Outcome.MATCHED_ID, on_invoice=True, on_ax=True),
        _unexplained("B", 1),
        DeviceResult("C", Outcome.INACTIVE_NOT_BILLED, on_invoice=True, last_data_days=500),
    ]
    values = kpis(Reconciliation(NOV, devices, customers=roll_up(devices)), [], 90)
    assert (values["td_units"], values["td_only"], values["match_pct"]) == (2, 1, 50.0)
    assert values["td_only_silent_90d"] == 0
