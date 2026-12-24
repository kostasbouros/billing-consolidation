"""AX agreements: what we charge customers, one row per agreement line (device x service).

Every sheet is read (41 = monitoring, 49 = subscriptions). Lines are de-duplicated on
(Συμφωνία, Αρ.Γρ.) here, before loading: the first sheet in workbook order wins.
Reading only the first sheet produced about 6,800 false unexplained devices.
"""

from collections.abc import Sequence
from dataclasses import astuple, dataclass
from datetime import date

from app.imports.errors import Issue
from app.imports.profiles import AX, Profile
from app.imports.table import read_sheet
from app.imports.workbook import Sheet


@dataclass(frozen=True)
class AxLine:
    ax_entity: str  # sheet name
    ax_entity_label: str | None  # from the profile; None for a sheet it doesn't list
    source_row: int
    contract_code: str | None
    project_group: str | None
    project_code: str | None
    project_name: str | None
    customer_code: str | None
    billing_customer_code: str | None
    billing_customer_name: str | None
    agreement: str | None
    line_no: str | None
    job_number: str | None
    vehicle_description: str | None
    vehicle_plate: str | None
    serial: str | None
    sim: str | None
    network_provider: str | None
    service: str | None
    service_description: str | None
    line_property: str | None
    quantity: float | None
    billing_frequency: str | None
    last_invoice_code: str | None
    last_invoice_date: date | None
    suspended: str | None
    postponed: str | None
    service_start: date | None
    service_end: date | None
    manager: str | None
    status: str | None
    business_line: str | None
    product: str | None
    trans_type: str | None

    def kept_values(self) -> tuple[object, ...]:
        """The imported columns only, without sheet and row: used to compare copies."""
        return astuple(self)[3:]


@dataclass(frozen=True)
class AxFile:
    lines: list[AxLine]
    issues: list[Issue]


def parse_ax(sheets: Sequence[Sheet], *, file_name: str, profile: Profile = AX) -> AxFile:
    lines: list[AxLine] = []
    issues: list[Issue] = []
    first: dict[tuple[str, str], AxLine] = {}
    for sheet in sheets:
        label = profile.sheet_labels.get(sheet.name)
        if label is None:
            issues.append(
                Issue(
                    "ax_unknown_sheet",
                    "warning",
                    f"Sheet '{sheet.name}' is not in the AX profile; imported under its own name",
                    sheet=sheet.name,
                )
            )
        parsed, sheet_issues = read_sheet(profile, sheet, file_name=file_name)
        issues += sheet_issues
        for row, values in parsed:
            line = AxLine(ax_entity=sheet.name, ax_entity_label=label, source_row=row, **values)
            if line.agreement is None or line.line_no is None:
                issues.append(
                    Issue(
                        "ax_missing_line_key",
                        "warning",
                        "Line has no Συμφωνία or Αρ.Γρ.; it cannot be de-duplicated",
                        sheet=sheet.name,
                        row=row,
                    )
                )
                lines.append(line)
                continue
            key = (line.agreement, line.line_no)
            kept = first.get(key)
            if kept is None:
                first[key] = line
                lines.append(line)
                continue
            same = kept.kept_values() == line.kept_values()
            issues.append(
                Issue(
                    "ax_duplicate_line",
                    "info" if same else "warning",
                    f"Same Συμφωνία and Αρ.Γρ. as sheet '{kept.ax_entity}' row {kept.source_row}"
                    + ("" if same else "; other columns differ")
                    + "; this copy was dropped",
                    sheet=sheet.name,
                    row=row,
                )
            )
    return AxFile(lines, issues)
