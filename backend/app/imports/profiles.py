"""Import profiles: what each source file looks like.

Shaped like the future `core.import_profile` row, so Phase 3 can seed the table from them.
A required column that is missing stops the import until a person matches it (ADR 0010); an
optional one loads as blank, with a warning.
Euro columns (cost, price, totals) are dropped until Phase 9 (ADR 0001).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

Source = Literal["invoice_3dt", "ax", "unit_listing"]

# text: trimmed string. key: IMEI/SERIAL/SIM/Identifier, never a float (see keys.key_text).
# number: int or float. date: calendar date. datetime_utc: already UTC.
# datetime_local: in the file's own time zone, converted to UTC. elapsed_days: "595 days ago".
Kind = Literal["text", "key", "number", "date", "datetime_utc", "datetime_local", "elapsed_days"]


@dataclass(frozen=True)
class Column:
    header: str
    field: str
    kind: Kind = "text"
    required: bool = True
    # The file's own heading, chosen by a person; NOT_LOADED leaves the field blank. None: header.
    chosen: str | None = None

    @property
    def heading(self) -> str:
        return self.chosen or self.header


NOT_LOADED = ""


def _optional(header: str, field: str, kind: Kind = "text") -> Column:
    return Column(header, field, kind, required=False)


@dataclass(frozen=True)
class Profile:
    source: Source
    header_row: int
    # Headers that, all present on the header row, identify this source.
    signature: frozenset[str]
    columns: tuple[Column, ...]
    # Known columns that are not imported. Any other unknown column raises a warning.
    dropped: frozenset[str] = frozenset()
    # Sheet name -> label. A sheet not listed imports with its raw name and a warning.
    sheet_labels: dict[str, str] = field(default_factory=dict)
    all_sheets: bool = False
    # Groups of optional fields of which a file must have at least one.
    either: tuple[tuple[str, ...], ...] = ()


INVOICE_3DT = Profile(
    source="invoice_3dt",
    header_row=1,
    signature=frozenset({"Invoice", "IMEI", "Service Name"}),
    columns=(
        Column("Invoice", "invoice"),
        Column("Unit Name", "unit_name"),
        Column("IMEI", "imei", "key"),
        Column("Company", "company"),
        Column("Service Name", "service_name"),
        _optional("Hours (Month)", "hours_month", "number"),
        _optional("Active Hours", "active_hours", "number"),
        _optional("% Active Time", "active_time_pct", "number"),
        _optional("Start Utc", "start_utc", "datetime_utc"),
        _optional("End Utc", "end_utc", "datetime_utc"),
    ),
    dropped=frozenset(
        {
            # Euro columns, until Phase 9 (ADR 0001).
            "Service Cost",
            "Address",
            "Cost",
            "Active Service Cost",
            "Active Address Cost",
            "Total Cost",
            # Not used by the reconciliation.
            "Company Units",
            "Distributor Units",
            "Group Units",
        }
    ),  # fmt: skip
)

AX = Profile(
    source="ax",
    header_row=1,
    signature=frozenset({"Συμφωνία", "Αρ.Γρ.", "SERIAL"}),
    columns=(
        _optional("Κωδ Σύμβασης", "contract_code"),
        _optional("Ομάδα Έργου", "project_group"),
        _optional("Έργο Κωδικός", "project_code"),
        _optional("Έργο Όνομα", "project_name"),
        _optional("Κωδ.Πελ.", "customer_code"),
        Column("Κωδ.Πελ.Τιμ.", "billing_customer_code"),
        Column("Πελάτης Τιμολόγησης", "billing_customer_name"),
        Column("Συμφωνία", "agreement"),
        Column("Αρ.Γρ.", "line_no"),
        Column("Job Number", "job_number"),
        # The file has two columns called Περιγραφή; table.header_names numbers repeats.
        _optional("Περιγραφή (1)", "vehicle_description"),
        Column("Αριθμός οχήματος", "vehicle_plate"),
        Column("SERIAL", "serial", "key"),
        _optional("SIM", "sim", "key"),
        _optional("Πάροχος Δικτύου", "network_provider"),
        _optional("Υπηρεσία", "service"),
        _optional("Περιγραφή (2)", "service_description"),
        Column("Ιδιότητα Γρ.", "line_property"),
        _optional("Ποσότητα", "quantity", "number"),
        Column("Περ.Τιμ/σης", "billing_frequency"),
        _optional("Κωδ.Τελ.Τιμ.", "last_invoice_code"),
        Column("Ημ.Τελ.Τιμ.", "last_invoice_date", "date"),
        _optional("Διακοπή", "suspended"),
        _optional("Αναβλήθηκε", "postponed"),
        Column("Έναρξη Υπηρεσίας", "service_start", "date"),
        Column("Λήξη Υπηρεσίας", "service_end", "date"),
        _optional("Διευθυντής", "manager"),
        _optional("STATUS", "status"),
        _optional("Γραμμή επιχ/σης", "business_line"),
        Column("PRODUCT", "product"),
        _optional("Trans Type", "trans_type"),
    ),
    # Checked against the November 2026 header row (plan 1.2).
    dropped=frozenset(
        {
            # Euro columns, until Phase 9 (ADR 0001).
            "Τιμή",
            "Έκπτωση Fix",
            "Σύνολο",
            "Υπόλοιπο Πελάτη",
            # Personal data not needed: e-mails and staff other than Διευθυντής.
            "email",
            "email2",
            "Διαχειριστής",
            "Υπεύθυνος",
            "Εργαζόμενος",
            # Not used by the reconciliation.
            "Έναρξη JN",
            "Εξ.Μαζ.Συμφ.",
            "Εξ.Μαζ.Έργ.",
        }
    ),  # fmt: skip
    sheet_labels={"41": "monitoring", "49": "subscriptions"},
    all_sheets=True,
)

UNIT_LISTING = Profile(
    source="unit_listing",
    header_row=4,
    signature=frozenset({"Identifier", "Unit SIM", "Last Data Elapsed"}),
    columns=(
        Column("Company", "company"),
        Column("Unit Name", "unit_name"),
        _optional("Unit Group", "unit_group"),
        Column("Identifier", "identifier", "key"),
        _optional("Last data received", "last_data_received", "datetime_local"),
        _optional("Unit SIM", "unit_sim", "key"),
        _optional("Last Data Elapsed", "last_data_elapsed_days", "elapsed_days"),
        _optional("Tags", "tags"),
        _optional("Product Type", "product_type"),
        _optional("Make", "make"),
        Column("Product Info", "product_info"),
        Column("Status", "status"),
        _optional("Created Date", "created_date", "datetime_local"),
        _optional("Unit Model", "unit_model"),
        _optional("Date Allocated", "date_allocated", "datetime_local"),
    ),
    dropped=frozenset(
        {
            # Free text and vehicle details that can identify people: not needed.
            "Notes",
            "Information",
            "VIN",
            "Color",
            "Year",
            "Sim Code",
            # Not used by the reconciliation.
            "tag",
            "Last Valid Point",
            "TCP",
            "test",
            "test2",
            "Model_1712069",
            "Model_1712070",
            "Tracker Type",
        }
    ),  # fmt: skip
    either=(("last_data_elapsed_days", "last_data_received"),),
)

PROFILES: tuple[Profile, ...] = (INVOICE_3DT, AX, UNIT_LISTING)


def profile_to_json(profile: Profile) -> dict[str, Any]:
    """The core.import_profile definition: plain JSON, sets as sorted lists."""
    return {
        "header_row": profile.header_row,
        "signature": sorted(profile.signature),
        "columns": [
            {"header": c.header, "field": c.field, "kind": c.kind, "required": c.required}
            for c in profile.columns
        ],
        "dropped": sorted(profile.dropped),
        "sheet_labels": dict(profile.sheet_labels),
        "all_sheets": profile.all_sheets,
        "either": [list(group) for group in profile.either],
    }


def profile_from_json(source: Source, data: Mapping[str, Any]) -> Profile:
    """A definition stored before `required` and `either` existed needs every column."""
    return Profile(
        source=source,
        header_row=int(data["header_row"]),
        signature=frozenset(data["signature"]),
        columns=tuple(
            Column(c["header"], c["field"], c["kind"], c.get("required", True))
            for c in data["columns"]
        ),
        dropped=frozenset(data["dropped"]),
        sheet_labels=dict(data["sheet_labels"]),
        all_sheets=bool(data["all_sheets"]),
        either=tuple(tuple(group) for group in data.get("either", [])),
    )
