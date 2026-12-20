"""Typed wrapper over openpyxl: every sheet, in workbook order, as rows of cell values."""

from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook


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
