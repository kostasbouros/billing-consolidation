"""Import profiles: what each source file looks like.

Shaped like the future `core.import_profile` row, so Phase 3 can seed the table from them.
Every kept column is required: a renamed column stops the import with a clear error.
Euro columns (cost, price, totals) are dropped until Phase 9 (ADR 0001).
"""

from dataclasses import dataclass, field
from typing import Literal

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
        Column("Hours (Month)", "hours_month", "number"),
        Column("Active Hours", "active_hours", "number"),
        Column("% Active Time", "active_time_pct", "number"),
        Column("Start Utc", "start_utc", "datetime_utc"),
        Column("End Utc", "end_utc", "datetime_utc"),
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
        Column("Κωδ Σύμβασης", "contract_code"),
        Column("Ομάδα Έργου", "project_group"),
        Column("Έργο Κωδικός", "project_code"),
        Column("Έργο Όνομα", "project_name"),
        Column("Κωδ.Πελ.", "customer_code"),
        Column("Κωδ.Πελ.Τιμ.", "billing_customer_code"),
        Column("Πελάτης Τιμολόγησης", "billing_customer_name"),
        Column("Συμφωνία", "agreement"),
        Column("Αρ.Γρ.", "line_no"),
        Column("Job Number", "job_number"),
        # The file has two columns called Περιγραφή; table.header_names numbers repeats.
        Column("Περιγραφή (1)", "vehicle_description"),
        Column("Αριθμός οχήματος", "vehicle_plate"),
        Column("SERIAL", "serial", "key"),
        Column("SIM", "sim", "key"),
        Column("Πάροχος Δικτύου", "network_provider"),
        Column("Υπηρεσία", "service"),
        Column("Περιγραφή (2)", "service_description"),
        Column("Ιδιότητα Γρ.", "line_property"),
        Column("Ποσότητα", "quantity", "number"),
        Column("Περ.Τιμ/σης", "billing_frequency"),
        Column("Κωδ.Τελ.Τιμ.", "last_invoice_code"),
        Column("Ημ.Τελ.Τιμ.", "last_invoice_date", "date"),
        Column("Διακοπή", "suspended"),
        Column("Αναβλήθηκε", "postponed"),
        Column("Έναρξη Υπηρεσίας", "service_start", "date"),
        Column("Λήξη Υπηρεσίας", "service_end", "date"),
        Column("Διευθυντής", "manager"),
        Column("STATUS", "status"),
        Column("Γραμμή επιχ/σης", "business_line"),
        Column("PRODUCT", "product"),
        Column("Trans Type", "trans_type"),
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
        Column("Unit Group", "unit_group"),
        Column("Identifier", "identifier", "key"),
        Column("Last data received", "last_data_received", "datetime_local"),
        Column("Unit SIM", "unit_sim", "key"),
        Column("Last Data Elapsed", "last_data_elapsed_days", "elapsed_days"),
        Column("Tags", "tags"),
        Column("Product Type", "product_type"),
        Column("Make", "make"),
        Column("Product Info", "product_info"),
        Column("Status", "status"),
        Column("Created Date", "created_date", "datetime_local"),
        Column("Unit Model", "unit_model"),
        Column("Date Allocated", "date_allocated", "datetime_local"),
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
)

PROFILES: tuple[Profile, ...] = (INVOICE_3DT, AX, UNIT_LISTING)
