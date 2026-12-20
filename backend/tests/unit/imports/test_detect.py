from pathlib import Path

import pytest

from app.imports.detect import detect
from app.imports.errors import UnknownSourceError
from app.imports.workbook import read_workbook
from tests.unit.imports.xlsx import (
    AX_HEADER,
    INVOICE_HEADER,
    UNIT_HEADER,
    UNIT_PREAMBLE,
    write_xlsx,
)


def test_reads_every_sheet_in_order_with_values(tmp_path: Path) -> None:
    path = write_xlsx(tmp_path / "x.xlsx", {"41": [["a", 1]], "49": [["b", 2]]})

    sheets = read_workbook(path)

    assert [(s.name, s.rows) for s in sheets] == [("41", [("a", 1)]), ("49", [("b", 2)])]


@pytest.mark.parametrize(
    ("sheets", "source"),
    [
        ({"November 2026": [INVOICE_HEADER]}, "invoice_3dt"),
        ({"41": [AX_HEADER], "49": [AX_HEADER]}, "ax"),
        ({"Sheet1": [*UNIT_PREAMBLE, UNIT_HEADER]}, "unit_listing"),
    ],
)
def test_detects_the_source_from_headers_not_the_file_name(
    tmp_path: Path, sheets: dict[str, list[list[object]]], source: str
) -> None:
    path = write_xlsx(tmp_path / "x.xlsx", sheets)

    assert detect(read_workbook(path), file_name="x.xlsx").source == source


def test_unknown_source_lists_the_headers_it_found(tmp_path: Path) -> None:
    path = write_xlsx(tmp_path / "x.xlsx", {"Data": [["Name", "Total"]]})

    with pytest.raises(UnknownSourceError) as caught:
        detect(read_workbook(path), file_name="x.xlsx")

    assert "x.xlsx" in str(caught.value)
    assert "Name, Total" in str(caught.value)
