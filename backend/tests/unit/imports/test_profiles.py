import pytest

from app.imports.profiles import AX, INVOICE_3DT, PROFILES, UNIT_LISTING, Profile
from app.imports.table import check_header, header_names
from tests.unit.imports import real_headers

EURO_COLUMNS = {"Cost", "Service Cost", "Total Cost", "Τιμή", "Έκπτωση Fix", "Σύνολο"}


def test_no_profile_keeps_a_euro_column() -> None:
    for profile in PROFILES:
        assert EURO_COLUMNS.isdisjoint(c.header for c in profile.columns), profile.source


def test_euro_and_personal_columns_are_listed_as_dropped() -> None:
    assert {"Service Cost", "Cost", "Total Cost"} <= INVOICE_3DT.dropped
    assert {"Τιμή", "Έκπτωση Fix", "Σύνολο", "email", "email2", "Υπόλοιπο Πελάτη"} <= AX.dropped


def test_ax_maps_the_two_description_columns_by_position() -> None:
    by_header = {c.header: c.field for c in AX.columns}
    assert by_header["Περιγραφή (1)"] == "vehicle_description"
    assert by_header["Περιγραφή (2)"] == "service_description"


def test_ax_sheet_labels_are_business_lines() -> None:
    assert AX.sheet_labels == {"41": "monitoring", "49": "subscriptions"}


def test_header_rows_match_the_files() -> None:
    assert INVOICE_3DT.header_row == 1
    assert AX.header_row == 1
    assert UNIT_LISTING.header_row == 4


def test_key_columns_are_read_as_keys() -> None:
    kinds = {(p.source, c.header): c.kind for p in PROFILES for c in p.columns}
    assert kinds[("invoice_3dt", "IMEI")] == "key"
    assert kinds[("ax", "SERIAL")] == "key"
    assert kinds[("ax", "SIM")] == "key"
    assert kinds[("unit_listing", "Identifier")] == "key"
    assert kinds[("unit_listing", "Unit SIM")] == "key"


def test_fields_are_unique_within_a_profile() -> None:
    for profile in PROFILES:
        fields = [c.field for c in profile.columns]
        assert len(fields) == len(set(fields)), profile.source


@pytest.mark.parametrize(
    ("profile", "header"),
    [
        (INVOICE_3DT, real_headers.INVOICE),
        (AX, real_headers.AX),
        (UNIT_LISTING, real_headers.UNIT_LISTING),
    ],
    ids=["invoice_3dt", "ax", "unit_listing"],
)
def test_the_real_header_rows_have_every_column_and_no_unknown_one(
    profile: Profile, header: list[str]
) -> None:
    index, issues = check_header(profile, header_names(header), file_name="real", sheet="S")

    assert len(index) == len(profile.columns)
    assert [i.column for i in issues] == []


def test_the_real_header_rows_have_the_expected_widths() -> None:
    assert (len(real_headers.INVOICE), len(real_headers.AX), len(real_headers.UNIT_LISTING)) == (
        19,
        43,
        29,
    )
