"""Issues found while reading a file, and the structural errors that stop an import.

Messages name files, sheets, rows and columns, never cell values: a value may be an IMEI,
a SIM, a plate or a person's name.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

Severity = Literal["info", "warning", "error"]


@dataclass(frozen=True)
class Issue:
    code: str
    severity: Severity
    message: str
    sheet: str | None = None
    row: int | None = None
    column: str | None = None


class ImportFileError(Exception):
    """The file cannot be read as the source it claims to be. Nothing from it is imported.

    code is stored with the batch's import_issue, so the UI can explain it.
    """

    def __init__(self, message: str, code: str = "file_error") -> None:
        super().__init__(message)
        self.code = code


class MissingColumnsError(ImportFileError):
    def __init__(
        self, file_name: str, sheet: str, header_row: int, missing: list[str], found: list[str]
    ) -> None:
        self.missing = missing
        self.found = found
        names = ", ".join(f"'{m}'" for m in missing)
        super().__init__(
            # Not what was found: a sheet with no headings has data on that row.
            f"{file_name}, sheet '{sheet}', header row {header_row}: missing column(s) {names}",
            code="missing_columns",
        )


class UnknownSourceError(ImportFileError):
    def __init__(self, file_name: str, headers: Mapping[str, Sequence[str]]) -> None:
        self.headers = headers
        seen = "; ".join(f"sheet '{s}': {', '.join(h)}" for s, h in headers.items())
        super().__init__(
            f"{file_name}: not a 3DT invoice, AX agreements or unit listing. Headers found: {seen}",
            code="unknown_source",
        )
