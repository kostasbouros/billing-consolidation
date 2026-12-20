"""Write small .xlsx files for parser tests. Every value is synthetic."""

from collections.abc import Mapping, Sequence
from pathlib import Path

from openpyxl import Workbook

from app.imports.profiles import AX, INVOICE_3DT, UNIT_LISTING

Rows = Sequence[Sequence[object]]


def write_xlsx(path: Path, sheets: Mapping[str, Rows]) -> Path:
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for row in rows:
            ws.append(list(row))
    wb.save(path)
    return path


def header(profile_headers: Sequence[str]) -> list[str]:
    """Real files repeat 'Περιγραφή'; the profile numbers the repeats."""
    return [h.removesuffix(" (1)").removesuffix(" (2)") for h in profile_headers]


INVOICE_HEADER = header([c.header for c in INVOICE_3DT.columns]) + ["Cost"]
AX_HEADER = header([c.header for c in AX.columns]) + ["Τιμή", "email"]
UNIT_HEADER = header([c.header for c in UNIT_LISTING.columns])
UNIT_PREAMBLE: list[list[object]] = [
    ["Unit Listing Report as at 26/11/2026 11:02"],
    ["Time Zone: (GMT+02:00) Athens"],
    [],
]
