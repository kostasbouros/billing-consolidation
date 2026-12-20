from dataclasses import fields
from datetime import date
from pathlib import Path

from app.imports.ax import AxFile, AxLine, parse_ax
from app.imports.profiles import AX
from app.imports.workbook import read_workbook
from tests.unit.imports.xlsx import AX_HEADER, write_xlsx

FIELDS = [c.field for c in AX.columns]


def ax_row(agreement: str, line_no: object, serial: object, **values: object) -> list[object]:
    """One AX line in header order; Τιμή and email at the end are dropped columns."""
    by_field: dict[str, object] = {
        "agreement": agreement,
        "line_no": line_no,
        "serial": serial,
        "line_property": "ΧΡΕΩΣΗ",
        "service_start": date(2025, 1, 1),
        "service_end": "1900-01-01",
        **values,
    }
    return [by_field.get(f) for f in FIELDS] + [12.5, "someone@example.com"]


def parse(tmp_path: Path, sheets: dict[str, list[list[object]]]) -> AxFile:
    path = write_xlsx(tmp_path / "ax.xlsx", {n: [AX_HEADER, *r] for n, r in sheets.items()})
    return parse_ax(read_workbook(path), file_name="ax.xlsx")


def test_line_fields_are_sheet_meta_plus_profile_fields() -> None:
    names = [f.name for f in fields(AxLine)]
    assert names == ["ax_entity", "ax_entity_label", "source_row", *FIELDS]


def test_reads_every_sheet_and_tags_it(tmp_path: Path) -> None:
    result = parse(
        tmp_path,
        {"41": [ax_row("AG-1", 1, "S1")], "49": [ax_row("AG-2", 1, "S1"), ax_row("AG-2", 2, None)]},
    )

    assert [(x.ax_entity, x.ax_entity_label, x.agreement, x.line_no) for x in result.lines] == [
        ("41", "monitoring", "AG-1", "1"),
        ("49", "subscriptions", "AG-2", "1"),
        ("49", "subscriptions", "AG-2", "2"),
    ]
    assert result.lines[0].service_end == date(1900, 1, 1)
    assert result.issues == []


def test_identical_copy_on_a_later_sheet_is_dropped_with_an_info_issue(tmp_path: Path) -> None:
    result = parse(tmp_path, {"41": [ax_row("AG-1", 1, "S1")], "49": [ax_row("AG-1", 1, "S1")]})

    assert [(x.ax_entity, x.source_row) for x in result.lines] == [("41", 2)]
    assert [(i.code, i.severity, i.sheet, i.row) for i in result.issues] == [
        ("ax_duplicate_line", "info", "49", 2)
    ]


def test_copy_that_differs_is_dropped_with_a_warning(tmp_path: Path) -> None:
    result = parse(tmp_path, {"41": [ax_row("AG-1", 1, "S1")], "49": [ax_row("AG-1", 1, "S2")]})

    assert [x.serial for x in result.lines] == ["S1"]
    assert [(i.code, i.severity) for i in result.issues] == [("ax_duplicate_line", "warning")]


def test_sheet_not_in_the_profile_keeps_its_raw_name_with_a_warning(tmp_path: Path) -> None:
    result = parse(tmp_path, {"55": [ax_row("AG-1", 1, "S1")]})

    assert (result.lines[0].ax_entity, result.lines[0].ax_entity_label) == ("55", None)
    assert [(i.code, i.sheet) for i in result.issues] == [("ax_unknown_sheet", "55")]


def test_line_without_agreement_or_line_number_is_kept_with_a_warning(tmp_path: Path) -> None:
    result = parse(tmp_path, {"41": [ax_row("AG-1", None, "S1"), ax_row("AG-1", None, "S2")]})

    assert len(result.lines) == 2
    assert [i.code for i in result.issues] == ["ax_missing_line_key", "ax_missing_line_key"]
