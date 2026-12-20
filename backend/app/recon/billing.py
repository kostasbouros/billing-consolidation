"""Step 10, billing currency: ΧΡΕΩΣΗ lines whose next invoice was due before the period end."""

import calendar
from dataclasses import dataclass
from datetime import date

from app.imports.ax import AxFile
from app.recon.period import Period, is_active_in

CHARGE = "ΧΡΕΩΣΗ"
# Περ.Τιμ/σης values seen in the November 2026 export, in months.
FREQUENCY_MONTHS = {"Μηνιαίο": 1, "Τρίμηνη": 3, "Εξαμηνιαία": 6, "Ετήσια": 12, "Διετία": 24}


@dataclass(frozen=True)
class BillingFlag:
    ax_entity: str
    source_row: int
    agreement: str | None
    line_no: str | None
    kind: str  # overdue / no_last_invoice_date / unknown_frequency
    due: date | None = None


def add_months(day: date, months: int) -> date:
    """Same day so many months later, clamped to the month's last day (31/8 + 3 = 30/11)."""
    year, month = divmod(day.month - 1 + months, 12)
    year += day.year
    month += 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def billing_flags(ax: AxFile, period: Period) -> list[BillingFlag]:
    flags = []
    for line in ax.lines:
        if line.line_property != CHARGE or not is_active_in(
            period, line.service_start, line.service_end
        ):
            continue
        months = FREQUENCY_MONTHS.get((line.billing_frequency or "").strip())
        where = (line.ax_entity, line.source_row, line.agreement, line.line_no)
        if months is None:
            flags.append(BillingFlag(*where, "unknown_frequency"))
        elif line.last_invoice_date is None:
            flags.append(BillingFlag(*where, "no_last_invoice_date"))
        elif (due := add_months(line.last_invoice_date, months)) < period.end:
            flags.append(BillingFlag(*where, "overdue", due))
    return flags
