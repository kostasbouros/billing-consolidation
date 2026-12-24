"""Read a source file as sheets of rows: .xlsx through openpyxl (every sheet, in workbook
order), .csv through the standard library (one sheet, every cell text)."""

import csv
import io
import zipfile
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

from app.imports.errors import ImportFileError, Issue


@dataclass(frozen=True)
class Sheet:
    name: str
    rows: list[tuple[object, ...]]


# upload_max_mb limits the packed size; an .xlsx is a zip, so this limits what it unpacks to.
# shortcut: one fixed 1 GB limit (real files not measured; `pytest -m real_data` would refuse
# them if they passed it); make it a setting if a real file ever comes near.
MAX_UNPACKED = 1024**3


def _check_unpacked(path: Path) -> None:
    """Refuse a workbook whose parts add up past MAX_UNPACKED (a zip bomb) before reading it."""
    try:
        with zipfile.ZipFile(path) as z:
            size = sum(info.file_size for info in z.infolist())
    except zipfile.BadZipFile:
        return  # not a zip: openpyxl reports it as before
    if size > MAX_UNPACKED:
        raise ImportFileError(
            f"{path.name} unpacks to more than {MAX_UNPACKED // 1024**2} MB", code="too_large"
        )


def read_workbook(path: Path, *, limit: int | None = None) -> list[Sheet]:
    """Every sheet; at most limit rows of each."""
    _check_unpacked(path)
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        return [
            Sheet(ws.title, [tuple(r) for r in ws.iter_rows(max_row=limit, values_only=True)])
            for ws in wb
        ]
    finally:
        wb.close()


def sheet_names(path: Path) -> list[str] | None:
    """Sheet names of a workbook, in order; None for a CSV, which has none."""
    if path.suffix.lower() == ".csv":
        return None
    _check_unpacked(path)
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
