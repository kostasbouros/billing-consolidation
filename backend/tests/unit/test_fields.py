"""The columns a widget may be split by without an approval of each (ADR 0014)."""

import pytest

from app.dashboards.fields import FIELDS, IN_DIMENSIONS, LEFT_OUT
from app.dashboards.measures import DIMENSIONS
from app.imports.profiles import PROFILES, Source

SOURCES: dict[Source, str] = {"invoice_3dt": "invoice", "ax": "ax", "unit_listing": "unit"}
DATES = {"date", "datetime_utc", "datetime_local"}


def test_every_loaded_column_is_offered_or_left_out_for_a_reason() -> None:
    """A new column of a file makes this fail, until someone decides."""
    for p in PROFILES:
        offered = {f.column for f in FIELDS.values() if f.source == SOURCES[p.source]}
        places = [offered, set(IN_DIMENSIONS[p.source]), set(LEFT_OUT[p.source])]
        assert set().union(*places) == {c.field for c in p.columns}, p.source
        assert sum(map(len, places)) == len(p.columns), p.source  # each in one place only


def test_what_names_a_person_a_vehicle_or_a_device_is_never_offered() -> None:
    never = {
        *("imei", "serial", "sim", "identifier", "unit_sim", "unit_name", "vehicle_plate"),
        *("vehicle_description", "job_number", "agreement", "line_no", "manager"),
        *("project_name", "project_code", "contract_code", "customer_code", "last_invoice_code"),
    }
    assert not never & {f.column for f in FIELDS.values()}


def test_only_a_date_has_a_year_a_quarter_and_a_month_and_it_has_nothing_else() -> None:
    kinds = {(SOURCES[p.source], c.field): c.kind for p in PROFILES for c in p.columns}
    parts: dict[tuple[str, str], set[str | None]] = {}
    for f in FIELDS.values():
        parts.setdefault((f.source, f.column), set()).add(f.part)
    for column, found in parts.items():
        is_date = kinds[column] in DATES
        assert found == ({"year", "quarter", "month"} if is_date else {None}), column
        assert is_date or kinds[column] == "text", column


def test_keys_do_not_clash_with_the_approved_breakdowns() -> None:
    assert not set(FIELDS) & set(DIMENSIONS)
    assert all(f.means for f in FIELDS.values())


@pytest.mark.parametrize(
    ("key", "several"),
    [("ax.network_provider", True), ("invoice.service_start.year", True), ("unit.make", False)],
)
def test_only_the_unit_listing_has_one_value_for_a_device(key: str, several: bool) -> None:
    assert FIELDS[key].several is several
