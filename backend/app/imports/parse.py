"""One entry point: read a workbook, detect its source, parse it."""

from pathlib import Path

from app.imports.ax import AxFile, parse_ax
from app.imports.detect import detect
from app.imports.invoice import InvoiceFile, parse_invoice
from app.imports.units import UnitListing, parse_unit_listing
from app.imports.workbook import read_workbook


def parse_file(path: Path) -> InvoiceFile | AxFile | UnitListing:
    sheets = read_workbook(path)
    match detect(sheets, file_name=path.name).source:
        case "invoice_3dt":
            return parse_invoice(sheets, file_name=path.name)
        case "ax":
            return parse_ax(sheets, file_name=path.name)
        case "unit_listing":
            return parse_unit_listing(sheets, file_name=path.name)
