"""Spreadsheet cells: text that starts like a formula must not run when the file is opened."""

from pathlib import Path
from types import SimpleNamespace

from app.db.exports import cell, write_csv


def test_text_that_starts_like_a_formula_is_written_as_text() -> None:
    assert cell("=1+1") == "'=1+1"
    assert cell("+30 210") == "'+30 210"
    assert cell("-x") == "'-x"
    assert cell("@SUM(A1)") == "'@SUM(A1)"
    assert cell("\tx") == "'\tx"


def test_ordinary_values_are_unchanged_and_numbers_keep_their_sign() -> None:
    assert cell("ACME") == "ACME"
    assert cell("") == ""
    assert cell(None) == ""
    assert cell(-3) == "-3"
    assert cell(True) == "true"
    assert cell(["a", "b"]) == "a; b"


def test_a_csv_row_is_guarded_too(tmp_path: Path) -> None:
    path = tmp_path / "x.csv"
    write_csv(path, ["name", "gap"], [SimpleNamespace(name="=cmd()", gap=-2)])
    assert path.read_text(encoding="utf-8-sig").splitlines() == ["name,gap", "'=cmd(),-2"]
