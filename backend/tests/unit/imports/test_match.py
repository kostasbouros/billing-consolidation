"""Matching columns (ADR 0010): recognising a file, suggesting columns, checking a person's choice.

Headings and values are synthetic. Expected values are written by hand."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.imports.errors import ImportFileError, MissingColumnsError, UnknownSourceError
from app.imports.match import (
    BadMatch,
    Match,
    best_header_row,
    check_match,
    headings_key,
    inspect,
    offered,
    suggest,
)
from app.imports.parse import Reading, read_file
from app.imports.profiles import AX, INVOICE_3DT, PROFILES, UNIT_LISTING
from app.imports.units import UnitListing, athens
from app.imports.workbook import Sheet
from tests.unit.imports.test_ax import ax_row
from tests.unit.imports.test_invoice import line
from tests.unit.imports.test_units import unit_row
from tests.unit.imports.xlsx import (
    AX_HEADER,
    INVOICE_HEADER,
    UNIT_HEADER,
    UNIT_PREAMBLE,
    write_xlsx,
)

Rows = list[list[object]]


def _rename(header: list[str], names: dict[str, str]) -> list[object]:
    return [names.get(h, h) for h in header]


def _units(tmp_path: Path, rows: Rows, header: list[object] | None = None, **kw: object) -> Reading:
    title = kw.pop("title", UNIT_PREAMBLE)
    path = write_xlsx(tmp_path / "u.xlsx", {"S": [*title, header or UNIT_HEADER, *rows]})  # type: ignore[misc]
    return read_file(path, **kw)  # type: ignore[arg-type]


def _listing(reading: Reading) -> UnitListing:
    assert isinstance(reading.parsed, UnitListing)
    return reading.parsed


# --- recognising -------------------------------------------------------------------------------


def test_known_headings_are_read_as_before(tmp_path: Path) -> None:
    reading = _units(tmp_path, [unit_row("A1")])
    assert (reading.how, reading.profile) == ("exact", UNIT_LISTING)
    assert _listing(reading).issues == []


def test_case_accents_and_spaces_do_not_matter(tmp_path: Path) -> None:
    header = _rename(AX_HEADER, {"Συμφωνία": "ΣΥΜΦΩΝΙΑ", "Job Number": " job  number "})
    path = write_xlsx(tmp_path / "a.xlsx", {"41": [header, ax_row("AG", 1, "S")]})
    reading = read_file(path)
    assert (reading.how, reading.profile.source) == ("similar", "ax")
    assert (
        reading.parsed
        == read_file(
            write_xlsx(tmp_path / "b.xlsx", {"41": [AX_HEADER, ax_row("AG", 1, "S")]})
        ).parsed
    )


def test_two_columns_that_differ_only_by_case_are_not_guessed_between(tmp_path: Path) -> None:
    header = [*_rename(UNIT_HEADER, {"Company": "COMPANY"}), "company"]
    with pytest.raises(ImportFileError):
        _units(tmp_path, [[*unit_row("A1"), "Other"]], header)


def test_reordered_columns_are_read_by_name(tmp_path: Path) -> None:
    row = unit_row("A1")
    reading = _units(tmp_path, [row[::-1]], list(UNIT_HEADER[::-1]))
    assert _listing(reading).units == _listing(_units(tmp_path, [row])).units


def test_a_heading_row_that_moved_is_found(tmp_path: Path) -> None:
    title = [*UNIT_PREAMBLE, ["Mobility"], []]
    reading = _units(tmp_path, [unit_row("A1")], title=title)
    assert reading.profile.header_row == 6
    (unit,) = _listing(reading).units
    assert (unit.identifier, unit.source_row) == ("A1", 7)


def test_a_missing_optional_column_is_blank_with_a_warning(tmp_path: Path) -> None:
    at = UNIT_HEADER.index("Unit SIM")
    reading = _units(tmp_path, [unit_row("A1")[:at] + unit_row("A1")[at + 1 :]],
                     [h for h in UNIT_HEADER if h != "Unit SIM"])  # fmt: skip
    listing = _listing(reading)
    assert listing.units[0].unit_sim is None
    assert [(i.code, i.severity, i.column, i.row) for i in listing.issues] == [
        ("column_missing", "warning", "Unit SIM", 4)
    ]


@pytest.mark.parametrize("column", ["Identifier", "Company", "Unit Name", "Status", "Product Info"])
def test_a_missing_required_column_is_named(tmp_path: Path, column: str) -> None:
    with pytest.raises(ImportFileError):
        _units(tmp_path, [unit_row("A1")], _rename(UNIT_HEADER, {column: "Something else"}))


def test_a_known_file_with_one_renamed_column_says_which_one_is_missing(tmp_path: Path) -> None:
    with pytest.raises(MissingColumnsError) as caught:
        _units(tmp_path, [unit_row("A1")], _rename(UNIT_HEADER, {"Company": "Client"}))
    assert caught.value.missing == ["Company"]


def test_a_unit_listing_needs_one_of_its_two_last_data_columns(tmp_path: Path) -> None:
    one = _rename(UNIT_HEADER, {"Last Data Elapsed": "x"})
    assert _units(tmp_path, [unit_row("A1")], one).profile.source == "unit_listing"
    both = _rename(UNIT_HEADER, {"Last Data Elapsed": "x", "Last data received": "y"})
    with pytest.raises(ImportFileError):
        _units(tmp_path, [unit_row("A1")], both)


def test_a_repeated_required_heading_waits_for_a_person(tmp_path: Path) -> None:
    with pytest.raises(MissingColumnsError):
        _units(tmp_path, [[*unit_row("A1"), "B2"]], [*UNIT_HEADER, "Company"])


def test_an_ax_sheet_without_the_columns_is_named_and_none_of_its_cells_are(tmp_path: Path) -> None:
    path = write_xlsx(
        tmp_path / "a.xlsx",
        {"41": [AX_HEADER, ax_row("AG", 1, "S")], "49": [["356812345678901", "ACME"]]},
    )
    with pytest.raises(MissingColumnsError) as caught:
        read_file(path)
    assert "sheet '49'" in str(caught.value)
    assert "ACME" not in str(caught.value) and "3568" not in str(caught.value)


# --- a match -----------------------------------------------------------------------------------

RENAMED = _rename(UNIT_HEADER, {"Identifier": "Device", "Company": "Client"})
FIELDS = {c.field: c.header for c in UNIT_LISTING.columns}
CHOSEN = {**FIELDS, "identifier": "Device", "company": "Client"}


def _match(columns: dict[str, str] = CHOSEN, id: int | None = None, row: int = 4) -> Match:  # noqa: A002
    return Match("unit_listing", row, columns, id)


def test_a_persons_match_reads_renamed_columns_as_if_they_had_their_own_names(
    tmp_path: Path,
) -> None:
    rows: Rows = [unit_row("A1"), unit_row("B2", company="Beta")]
    reading = _units(tmp_path, rows, RENAMED, match=_match())
    assert reading.how == "person"
    assert _listing(reading) == _listing(_units(tmp_path, rows))


def test_an_optional_column_left_out_of_a_match_is_not_loaded(tmp_path: Path) -> None:
    columns = {f: h for f, h in CHOSEN.items() if f != "tags"}
    row = unit_row("A1", tags="blue")
    listing = _listing(_units(tmp_path, [row], RENAMED, match=_match(columns)))
    assert listing.units[0].tags is None
    assert [(i.code, i.column) for i in listing.issues] == [("column_missing", "Tags")]


def test_a_saved_match_is_used_when_its_headings_are_there_newest_first(tmp_path: Path) -> None:
    other = _match({**CHOSEN, "identifier": "Unit no"}, id=9)
    older = _match({**CHOSEN, "company": "Device", "identifier": "Client"}, id=3)
    header = [*RENAMED[::-1], "New column"]
    row = [*unit_row("A1")[::-1], "x"]
    reading = _units(tmp_path, [row], header, saved=[other, _match(id=7), older])
    assert (reading.how, reading.match_id) == ("saved", 7)
    assert _listing(reading).units[0].identifier == "A1"


def test_a_saved_match_finds_its_headings_on_another_row(tmp_path: Path) -> None:
    reading = _units(
        tmp_path, [unit_row("A1")], RENAMED, title=[*UNIT_PREAMBLE, []], saved=[_match(id=7)]
    )
    assert (reading.how, reading.profile.header_row) == ("saved", 5)


def test_exact_headings_win_over_a_saved_match(tmp_path: Path) -> None:
    swapped = _match({**FIELDS, "company": "Unit Name", "unit_name": "Company"}, id=7)
    assert _units(tmp_path, [unit_row("A1")], saved=[swapped]).how == "exact"


def test_a_saved_match_brings_an_optional_column_that_was_renamed(tmp_path: Path) -> None:
    header = _rename(UNIT_HEADER, {"Unit SIM": "SIM card"})
    saved = _match({**FIELDS, "unit_sim": "SIM card"}, id=7)
    reading = _units(tmp_path, [unit_row("A1", unit_sim="8930")], header, saved=[saved])
    assert (reading.how, _listing(reading).units[0].unit_sim) == ("saved", "8930")


def test_a_match_applies_to_every_ax_sheet_that_has_its_headings(tmp_path: Path) -> None:
    renamed = _rename(AX_HEADER, {"SERIAL": "Serial no"})
    path = write_xlsx(
        tmp_path / "a.xlsx",
        {"41": [AX_HEADER, ax_row("AG", 1, "S1")], "49": [renamed, ax_row("AG", 2, "S2")]},
    )
    columns = {c.field: c.header for c in AX.columns} | {"serial": "Serial no"}
    reading = read_file(path, match=Match("ax", 1, columns))
    assert [x.serial for x in reading.parsed.lines] == ["S1", "S2"]  # type: ignore[union-attr]


def test_a_csv_with_other_headings_is_read_with_a_match(tmp_path: Path) -> None:
    path = tmp_path / "u.csv"
    path.write_text(
        "Device\tClient\tUnit Name\tStatus\tProduct Info\tLast data received\n"
        "A1\tAcme\tABC\tActive\tP\t25/11/2026 10:00\n",
        encoding="utf-8",
    )
    columns = {
        "identifier": "Device", "company": "Client", "unit_name": "Unit Name", "status": "Status",
        "product_info": "Product Info", "last_data_received": "Last data received",
    }  # fmt: skip
    listing = _listing(
        read_file(path, match=_match(columns, row=1), report_date=datetime(2026, 11, 26, 11, 2))
    )
    assert [(u.identifier, u.company, u.last_data_elapsed_days) for u in listing.units] == [
        ("A1", "Acme", 1)
    ]


# --- report date, days without data, invoice month ----------------------------------------------


@pytest.mark.parametrize(
    "written", ["01/10/2026 01:17", "01 Oct 2026 01:17", "1 October 2026 01:17"]
)
def test_the_report_date_is_read_in_both_formats(tmp_path: Path, written: str) -> None:
    title: Rows = [[f"Unit Listing Report as at {written}"], ["Time Zone: (GMT+03:00) Athens"], []]
    reading = _units(tmp_path, [unit_row("A1")], title=title)
    assert _listing(reading).snapshot_at == datetime(2026, 9, 30, 22, 17, tzinfo=UTC)


def test_without_a_report_date_a_person_gives_it_in_athens_time(tmp_path: Path) -> None:
    title: Rows = [["Unit Listing"], [], []]
    with pytest.raises(ImportFileError) as caught:
        _units(tmp_path, [unit_row("A1")], title=title)
    assert caught.value.code == "snapshot_missing"
    given = datetime(2026, 7, 1, 12, 0)
    reading = _units(tmp_path, [unit_row("A1")], title=title, report_date=given)
    assert _listing(reading).snapshot_at == datetime(2026, 7, 1, 9, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("local", "hours"),
    [
        (datetime(2026, 3, 29, 2, 59), 2),  # the last Sunday of March
        (datetime(2026, 3, 29, 4, 0), 3),
        (datetime(2026, 10, 25, 2, 59), 3),  # the last Sunday of October
        (datetime(2026, 10, 25, 4, 0), 2),
        (datetime(2026, 12, 24, 12, 0), 2),
    ],
)
def test_athens_time_follows_summer_time(local: datetime, hours: int) -> None:
    assert athens(local).utcoffset(None) == timedelta(hours=hours)


@pytest.mark.parametrize(
    ("received", "days"),
    [
        (datetime(2026, 11, 20, 11, 2), 6),
        (datetime(2026, 11, 20, 11, 3), 5),  # not yet six whole days
        (datetime(2026, 11, 27, 9, 0), 0),  # after the report: never below 0
        (None, None),
    ],
)
def test_days_since_last_data_are_worked_out_when_the_column_is_blank(
    tmp_path: Path, received: datetime | None, days: int | None
) -> None:
    row = unit_row("A1", last_data_elapsed_days=None, last_data_received=received)
    assert _listing(_units(tmp_path, [row])).units[0].last_data_elapsed_days == days


def test_an_invoice_sheet_with_another_name_uses_the_month_of_the_upload(tmp_path: Path) -> None:
    path = write_xlsx(tmp_path / "i.xlsx", {"Sheet1": [INVOICE_HEADER, line(1)]})
    parsed = read_file(path, period="2026-11").parsed
    assert parsed.period == "2026-11"  # type: ignore[union-attr]
    assert [(i.code, i.severity) for i in parsed.issues] == [
        ("invoice_period_from_upload", "warning")
    ]
    with pytest.raises(ImportFileError) as caught:
        read_file(path, period="2026-09")
    assert caught.value.code == "period_mismatch"


# --- the page: what is offered, suggested, checked -----------------------------------------------


def test_euro_and_personal_columns_are_never_offered() -> None:
    names = ["IMEI", "Cost", " total  COST", "email", "ΤΙΜΗ", "Τιμή (2)", "VIN", None, "Client"]
    assert offered(names) == ["IMEI", "Client"]


def test_no_kept_column_is_hidden_by_another_files_dropped_list() -> None:
    for p in PROFILES:
        headers = [c.header for c in p.columns]
        assert offered(headers) == headers


def test_suggestions_say_how_sure_they_are() -> None:
    names = ["identifier", "Client", "Unit Name", "State", "Zzz"]
    got = suggest(UNIT_LISTING, names, None)
    assert got["identifier"] == ("identifier", "same")
    assert got["unit_name"] == ("Unit Name", "same")
    assert got["company"] == ("Client", "check")
    assert "product_info" not in got
    assert len({heading for heading, _ in got.values()}) == len(got)  # each column once


def test_a_saved_match_fills_in_what_the_names_do_not() -> None:
    names = ["Zzz", "Client", "Unit Name"]
    saved = _match({"identifier": "Zzz", "company": "Client"}, id=7)
    got = suggest(UNIT_LISTING, names, saved)
    assert got["identifier"] == ("Zzz", "saved")
    assert got["company"] == ("Client", "saved")


def test_a_column_shows_how_many_rows_are_filled_and_three_examples() -> None:
    sheet = Sheet(
        "S", [("ID", "Cost"), ("A1", 5), (None, 6), ("A1", 7), ("B2", 8), ("C", 9), ("D", 1)]
    )
    (column,) = inspect([sheet], 1)
    assert (column.name, column.filled) == ("ID", 5)
    assert column.examples == ["A1", "B2", "C"]


def test_a_column_that_does_not_fit_is_warned_about() -> None:
    rows: list[tuple[object, ...]] = [
        (str(i), "Acme", None if i % 3 else "x", "hello", "01/11/2026") for i in range(30)
    ]
    sheet = Sheet("S", [("Id", "Company", "Sparse", "Text", "Date"), *rows])
    by = {c.name: c.warnings for c in inspect([sheet], 1)}
    assert "key" not in by["Id"]
    assert by["Company"]["key"] == "repeated"
    assert by["Sparse"]["key"] == "mostly_empty"
    assert by["Text"]["date"] == by["Text"]["datetime_local"] == "not_dates"
    assert "date" not in by["Date"]
    assert by["Text"]["elapsed_days"] == "not_elapsed"
    assert by["Text"]["number"] == "not_numbers"


def test_an_empty_column_is_warned_about_for_every_kind() -> None:
    (column,) = inspect([Sheet("S", [("A",), (None,), (" ",)])], 1)
    assert set(column.warnings.values()) == {"empty"}


def test_the_heading_row_is_the_one_that_looks_most_like_headings() -> None:
    rows: list[tuple[object, ...]] = [
        ("Report",),
        (),
        ("Device", "Client", "Unit Name"),
        ("A", "B", "C"),
    ]
    assert best_header_row([Sheet("S", rows)]) == 3


GOOD = {
    "invoice": "Invoice", "unit_name": "Unit", "imei": "Device", "company": "Company",
    "service_name": "Service Name",
}  # fmt: skip
NAMES = ["Invoice", "Unit", "Device", "Company", "Service Name", "Cost"]


def test_a_complete_match_is_accepted() -> None:
    check_match(INVOICE_3DT, GOOD, NAMES)


@pytest.mark.parametrize(
    ("change", "says"),
    [
        ({"imei": None}, "IMEI"),  # a required column is not chosen
        ({"imei": "Nowhere"}, "Nowhere"),  # not a heading of the file
        ({"imei": "Unit"}, "Unit"),  # used twice
        ({"hours_month": "Cost"}, "Cost"),  # a euro column
        ({"nonsense": "Device"}, "nonsense"),  # not a field
    ],
)
def test_a_bad_match_is_refused(change: dict[str, str | None], says: str) -> None:
    columns = {k: v for k, v in {**GOOD, **change}.items() if v is not None}
    with pytest.raises(BadMatch, match=says):
        check_match(INVOICE_3DT, columns, NAMES)


def test_a_unit_listing_match_needs_one_last_data_column() -> None:
    columns = {f: h for f, h in FIELDS.items() if not f.startswith("last_data")}
    names = list(FIELDS.values())
    with pytest.raises(BadMatch, match="Last"):
        check_match(UNIT_LISTING, columns, names)
    check_match(UNIT_LISTING, {**columns, "last_data_received": "Last data received"}, names)


def test_the_headings_key_ignores_order_and_case() -> None:
    assert headings_key(["A b", "Γ"]) == headings_key(["γ", None, "a  B"])
    assert headings_key(["A"]) != headings_key(["A", "B"])


# --- the customer-invoices report ----------------------------------------------------------------


def test_the_customer_invoices_report_is_explained(tmp_path: Path) -> None:
    header = ["Τιμολόγιο", "Ημερομηνία", "Κωδ. Πελάτη", "Επωνυμία Πελάτη", "Καθαρή Αξία", "ΦΠΑ"]
    path = write_xlsx(
        tmp_path / "t.xlsx", {"S": [header, ["ΤΠ-1", "01/10/2026", "C1", "ACME", 1, 2]]}
    )
    with pytest.raises(ImportFileError) as caught:
        read_file(path)
    assert caught.value.code == "customer_invoices"
    assert "AX agreements" in str(caught.value)
    assert "ACME" not in str(caught.value)


def test_an_unknown_file_with_a_device_column_is_not_taken_for_customer_invoices(
    tmp_path: Path,
) -> None:
    header = ["Τιμολόγιο", "Ημερομηνία", "Πελάτης", "Αξία", "Serial Number"]
    path = write_xlsx(tmp_path / "t.xlsx", {"S": [header]})
    with pytest.raises(UnknownSourceError):
        read_file(path)


@pytest.mark.parametrize("name", ["invoice_3dt.xlsx", "ax.xlsx", "unit_listing.xlsx"])
def test_the_fixture_files_are_recognised_exactly_and_their_columns_raise_no_doubt(
    name: str,
) -> None:
    from app.imports.workbook import read_workbook

    path = Path(__file__).parents[2] / "fixtures" / name
    reading = read_file(path)
    assert reading.how == "exact"
    sheets = read_workbook(path)
    columns = {c.name: c for c in inspect(sheets, reading.profile.header_row)}
    required = [c for c in reading.profile.columns if c.required]
    doubts = [(c.header, columns[c.header].warnings.get(c.kind)) for c in required]
    assert [d for d in doubts if d[1]] == []


def test_a_greek_alias_is_suggested_whatever_its_case_accents_or_final_sigma() -> None:
    got = suggest(AX, ["ΠΕΛΑΤΗΣ", "Πινακίδα"], None)
    assert got["billing_customer_name"] == ("ΠΕΛΑΤΗΣ", "check")
    assert got["vehicle_plate"] == ("Πινακίδα", "check")
