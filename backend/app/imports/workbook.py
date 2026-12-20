"""Read a source file as sheets of rows: .xlsx through openpyxl (every sheet, in workbook
order), .csv through the standard library (one sheet, every cell text)."""

import csv
import io
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

from app.imports.errors import ImportFileError, Issue


@dataclass(frozen=True)
class Sheet:
    name: str
    rows: list[tuple[object, ...]]


def read_workbook(path: Path) -> list[Sheet]:
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        return [Sheet(ws.title, [tuple(r) for r in ws.iter_rows(values_only=True)]) for ws in wb]
    finally:
        wb.close()


def sheet_names(path: Path) -> list[str] | None:
    """Sheet names of a workbook, in order; None for a CSV, which has none."""
    if path.suffix.lower() == ".csv":
        return None
    wb = load_workbook(path, read_only=True)
    try:
        return list(wb.sheetnames)
    finally:
        wb.close()


CSV_DELIMITERS = (";", "\t", ",")  # tried in this order; the header row decides


def read_csv(path: Path) -> tuple[str, list[Issue]]:
    """The file's text: UTF-8 (with or without BOM), else Windows-1253 (Greek) with an issue."""
    data = path.read_bytes()
    try:
        return data.decode("utf-8-sig"), []
    except UnicodeDecodeError:
        pass
    try:
        text = data.decode("cp1253")
    except UnicodeDecodeError:
        raise ImportFileError(
            f"{path.name}: not readable as UTF-8 or Windows-1253 (Greek) text",
            code="csv_encoding",
        ) from None
    return text, [
        Issue("csv_windows_1253", "info", f"{path.name}: read as Windows-1253 (Greek), not UTF-8")
    ]


def csv_sheet(text: str, name: str, delimiter: str, *, limit: int | None = None) -> Sheet:
    """Rows split on delimiter (at most limit of them). Every cell is text; empty is None."""
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    rows: list[tuple[object, ...]] = []
    for row in reader:
        if limit is not None and len(rows) >= limit:
            break
        rows.append(tuple(cell if cell.strip() else None for cell in row))
    return Sheet(name, rows)
