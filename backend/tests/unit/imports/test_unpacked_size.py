"""An .xlsx is a zip: upload_max_mb limits the packed size, MAX_UNPACKED the unpacked one, so a
small file that unpacks to gigabytes (a zip bomb) is refused before openpyxl reads it."""

from pathlib import Path

import pytest

from app.imports import workbook
from app.imports.errors import ImportFileError
from app.imports.workbook import read_workbook, sheet_names
from tests.unit.imports.xlsx import write_xlsx


def _book(tmp_path: Path) -> Path:
    path = tmp_path / "book.xlsx"
    write_xlsx(path, {"Sheet1": [["IMEI", "Status"], ["123", "Active"]]})
    return path


def test_a_workbook_under_the_limit_is_read(tmp_path: Path) -> None:
    assert sheet_names(_book(tmp_path)) == ["Sheet1"]


@pytest.mark.parametrize("read", [read_workbook, sheet_names])
def test_a_workbook_that_unpacks_past_the_limit_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, read: object
) -> None:
    path = _book(tmp_path)
    monkeypatch.setattr(workbook, "MAX_UNPACKED", 1000)  # the tiny book unpacks to a few KB

    with pytest.raises(ImportFileError) as refused:
        read(path)  # type: ignore[operator]
    assert refused.value.code == "too_large"
