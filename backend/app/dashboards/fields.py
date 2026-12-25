"""The columns of the loaded files that a count can be split or filtered by, without an approval of
each (ADR 0014). Pure: no database, no HTTP. Their names are texts of the web app
(frontend/src/i18n, dashboards.dimension.ax, .unit and .invoice).

Every column the import profiles load is in one of three places, which a test checks: FIELDS,
IN_DIMENSIONS (a dimension of app.dashboards.measures reads it) or LEFT_OUT, with the reason.
A key is saved in widgets, so it is never renamed or used again.
"""

from dataclasses import dataclass
from typing import Literal, get_args

from app.dimensions import BlankDimension
from app.imports.profiles import Source

Prefix = Literal["ax", "unit", "invoice"]
Part = Literal["year", "quarter", "month"]


@dataclass(frozen=True, slots=True)
class Field:
    key: str  # "ax.network_provider", or for a date "ax.service_start.year"
    source: Prefix
    column: str
    part: Part | None  # None: text, as written
    means: str  # for the AI

    @property
    def several(self) -> bool:
        """A device has one row in the unit listing, but can have several lines in the others."""
        return self.source != "unit"


_TEXT: dict[Prefix, dict[str, tuple[str, str]]] = {
    "ax": {
        "product": ("product", "product written on the AX line"),
        "network_provider": ("network_provider", "mobile network provider of the SIM"),
        "billing_frequency": (
            "billing_frequency",
            "how often the line is invoiced: Μηνιαίο monthly, Τρίμηνη every 3 months, "
            "Εξαμηνιαία every 6 months, Ετήσια yearly, Διετία every 2 years",
        ),
        "line_property": (
            "line_property",
            "whether the line is charged: ΧΡΕΩΣΗ charged, ΜΗ_ΧΡΕΩΣΗ not charged",
        ),
        "service": ("service", "service code"),
        "service_description": ("service_description", "service name"),
        "project_group": ("project_group", "project group"),
        "sector": ("business_line", "the customer's sector: private person, company, trade..."),
        "status": ("status", "status code of the line"),
        "trans_type": ("trans_type", "transaction type"),
        "suspended": ("suspended", "suspended (Διακοπή), as AX writes it"),
        "postponed": ("postponed", "postponed (Αναβλήθηκε), as AX writes it"),
    },
    "unit": {
        "product_type": ("product_type", "product type"),
        "make": ("make", "make of the vehicle"),
        "unit_model": ("unit_model", "model of the tracking unit"),
        "unit_group": ("unit_group", "group the unit is in"),
        "tags": ("tags", "tags of the unit"),
    },
    "invoice": {"number": ("invoice", "number of the 3DT invoice")},
}
_DATES: dict[Prefix, dict[str, tuple[str, str]]] = {
    "ax": {
        "service_start": ("service_start", "start of the service"),
        "service_end": ("service_end", "end of the service; most lines have none"),
        "last_invoice_date": ("last_invoice_date", "last invoice to the customer"),
    },
    "unit": {
        "created_date": ("created_date", "creation of the unit in 3DT"),
        "date_allocated": ("date_allocated", "allocation of the unit to its company"),
        "last_data_received": ("last_data_received", "last data from the unit"),
    },
    "invoice": {"service_start": ("start_utc", "start of the service on the 3DT invoice")},
}


def _fields() -> list[Field]:
    out = []
    for source in get_args(Prefix):
        for name, (column, means) in _TEXT[source].items():
            out.append(Field(f"{source}.{name}", source, column, None, means))
        for name, (column, means) in _DATES[source].items():
            for part in get_args(Part):
                key = f"{source}.{name}.{part}"
                out.append(Field(key, source, column, part, f"{part} of: {means}"))
    return out


FIELDS: dict[str, Field] = {f.key: f for f in _fields()}


def can_be_blank(key: str) -> bool:
    """Whether a device filter can ask for the devices with no value for it."""
    return key in FIELDS or key in get_args(BlankDimension)


IN_DIMENSIONS: dict[Source, tuple[str, ...]] = {
    "invoice_3dt": ("company", "service_name"),
    "ax": ("billing_customer_code", "billing_customer_name"),
    "unit_listing": ("product_info", "status"),
}
_IDENTIFIES = "it identifies a person, a vehicle or a device"
_ONE_CUSTOMER = "it is one customer's contract, project or document, and can hold a name"
_NUMBER = "it is a quantity, not a group"
LEFT_OUT: dict[Source, dict[str, str]] = {
    "invoice_3dt": {
        "unit_name": _IDENTIFIES,
        "imei": _IDENTIFIES,
        "hours_month": _NUMBER,
        "active_hours": _NUMBER,
        "active_time_pct": _NUMBER,
        "end_utc": "it is the end of the invoiced month",
    },
    "ax": {
        "agreement": _IDENTIFIES,
        "line_no": _IDENTIFIES,
        "job_number": _IDENTIFIES,
        "vehicle_description": _IDENTIFIES,
        "vehicle_plate": _IDENTIFIES,
        "serial": _IDENTIFIES,
        "sim": _IDENTIFIES,
        "manager": _IDENTIFIES,
        "contract_code": _ONE_CUSTOMER,
        "project_code": _ONE_CUSTOMER,
        "project_name": _ONE_CUSTOMER,
        "last_invoice_code": _ONE_CUSTOMER,
        "customer_code": "customers are split by who is billed",
        "quantity": _NUMBER,
    },
    "unit_listing": {
        "unit_name": _IDENTIFIES,
        "identifier": _IDENTIFIES,
        "unit_sim": _IDENTIFIES,
        "last_data_elapsed_days": _NUMBER,
        "company": "the company is read from the invoice",
    },
}
