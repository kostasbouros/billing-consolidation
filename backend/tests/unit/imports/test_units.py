from dataclasses import fields
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.imports.errors import ImportFileError
from app.imports.profiles import UNIT_LISTING
from app.imports.units import Unit, UnitListing, parse_unit_listing
from app.imports.workbook import read_workbook
from tests.unit.imports.xlsx import UNIT_HEADER, UNIT_PREAMBLE, write_xlsx

FIELDS = [c.field for c in UNIT_LISTING.columns]


def unit_row(identifier: object, status: str = "Active", **values: object) -> list[object]:
    by_field: dict[str, object] = {
        "company": "Acme",
        "identifier": identifier,
        "status": status,
        "product_type": " SFM",
        "last_data_elapsed_days": "595 days ago",
        "last_data_received": datetime(2025, 4, 10, 12, 0),
        **values,
    }
    return [by_field.get(f) for f in FIELDS]


def parse(
    tmp_path: Path, rows: list[list[object]], preamble: list[list[object]] = UNIT_PREAMBLE
) -> UnitListing:
    path = write_xlsx(tmp_path / "units.xlsx", {"Sheet1": [*preamble, UNIT_HEADER, *rows]})
    return parse_unit_listing(read_workbook(path), file_name="units.xlsx")


def test_unit_fields_are_the_profile_fields() -> None:
    assert [f.name for f in fields(Unit)] == ["source_row", *FIELDS]


def test_snapshot_time_comes_from_the_title_in_its_time_zone(tmp_path: Path) -> None:
    result = parse(tmp_path, [unit_row("A1")])

    assert result.snapshot_at == datetime(2026, 11, 26, 9, 2, tzinfo=UTC)


def test_reads_units_with_trimmed_product_type_and_elapsed_days(tmp_path: Path) -> None:
    (unit,) = parse(tmp_path, [unit_row(356812345678901)]).units

    assert unit.source_row == 5
    assert unit.identifier == "356812345678901"
    assert unit.product_type == "SFM"
    assert unit.last_data_elapsed_days == 595
    assert unit.last_data_received == datetime(2025, 4, 10, 10, 0, tzinfo=UTC)


def test_duplicate_identifier_is_kept_and_reported(tmp_path: Path) -> None:
    result = parse(tmp_path, [unit_row("ab 1"), unit_row("AB1", status="Inactive")])

    assert len(result.units) == 2
    assert [(i.code, i.severity, i.row) for i in result.issues] == [
        ("unit_duplicate_identifier", "info", 6)
    ]


@pytest.mark.parametrize(
    "preamble",
    [
        [["Unit Listing Report"], ["Time Zone: (GMT+02:00) Athens"], []],
        [["Unit Listing Report as at 26/11/2026 11:02"], ["Athens"], []],
    ],
)
def test_missing_snapshot_time_or_zone_stops_the_import(
    tmp_path: Path, preamble: list[list[object]]
) -> None:
    with pytest.raises(ImportFileError, match="units.xlsx"):
        parse(tmp_path, [unit_row("A1")], preamble=preamble)
