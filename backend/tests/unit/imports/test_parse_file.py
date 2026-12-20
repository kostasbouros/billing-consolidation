from pathlib import Path

from app.imports.ax import AxFile
from app.imports.invoice import InvoiceFile
from app.imports.parse import parse_file
from app.imports.units import UnitListing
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


def test_parse_file_detects_and_parses_each_source(tmp_path: Path) -> None:
    inv = write_xlsx(tmp_path / "a.xlsx", {"November 2026": [INVOICE_HEADER, line(1)]})
    ax = write_xlsx(tmp_path / "b.xlsx", {"41": [AX_HEADER, ax_row("AG", 1, "S")]})
    units = write_xlsx(tmp_path / "c.xlsx", {"U": [*UNIT_PREAMBLE, UNIT_HEADER, unit_row("A")]})

    assert isinstance(parse_file(inv), InvoiceFile)
    assert isinstance(parse_file(ax), AxFile)
    assert isinstance(parse_file(units), UnitListing)
