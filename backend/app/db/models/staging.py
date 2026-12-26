"""staging schema (plan 4.2): one row per source line, never edited after load.

Line columns carry the parser record fields (app.imports) under the same names, plus
device_key and vehicle_key (app.imports.keys). No euro columns before Phase 9 (ADR 0001).
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base, IdTimestamps
from app.db.models.core import DISTRIBUTOR_FK, SOURCES, USER_FK, one_of

SCHEMA = "staging"
BATCH_STATUSES = (
    "uploaded",
    "validating",
    "needs_mapping",
    "needs_review",
    "ready",
    "failed",
    "superseded",
)
SEVERITIES = ("info", "warning", "error")


class ImportBatch(IdTimestamps, Base):
    """One uploaded file. source_type is NULL until the file is detected."""

    __tablename__ = "import_batch"
    __table_args__ = (
        one_of("source_type", SOURCES),
        one_of("status", BATCH_STATUSES),
        # A file already imported is refused; one that failed may be uploaded again.
        Index(
            "uq_import_batch_sha256_not_failed",
            "sha256",
            unique=True,
            postgresql_where=text("status <> 'failed'"),
        ),
        Index("ix_import_batch_period_source_type_status", "period", "source_type", "status"),
        {"schema": SCHEMA},
    )

    source_type: Mapped[str | None] = mapped_column(Text)
    period: Mapped[date] = mapped_column(Date, ForeignKey("core.period.period"))
    original_filename: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    # AX business line chosen at upload for a CSV file, which has no sheet names.
    ax_entity: Mapped[str | None] = mapped_column(Text)
    # Whose 3DTracking file it is, as a person said (ADR 0017); never set on an AX file.
    distributor_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(DISTRIBUTOR_FK))
    sheet_names: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    header_row: Mapped[int | None] = mapped_column(Integer)
    # How the columns were matched, when not by their exact names (app.db.column_match).
    column_match: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    detected_period: Mapped[date | None] = mapped_column(Date)
    snapshot_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    row_count: Mapped[int | None] = mapped_column(Integer)
    rejected_count: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text, server_default=text("'uploaded'"))
    uploaded_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(USER_FK))
    confirmed_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(USER_FK))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    superseded_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("staging.import_batch.id")
    )


class ImportIssue(IdTimestamps, Base):
    """Messages name sheet, row and column, never a cell value (app.imports.errors)."""

    __tablename__ = "import_issue"
    __table_args__ = (one_of("severity", SEVERITIES), {"schema": SCHEMA})

    batch_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("staging.import_batch.id", ondelete="CASCADE"), index=True
    )
    severity: Mapped[str] = mapped_column(Text)
    code: Mapped[str] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text)
    sheet: Mapped[str | None] = mapped_column(Text)
    row: Mapped[int | None] = mapped_column(Integer)
    column_name: Mapped[str | None] = mapped_column(Text)


class _Line(IdTimestamps):
    """Columns every line table has: where the row came from and its match keys."""

    batch_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("staging.import_batch.id", ondelete="CASCADE"), index=True
    )
    source_row: Mapped[int] = mapped_column(Integer)
    device_key: Mapped[str | None] = mapped_column(Text, index=True)
    vehicle_key: Mapped[str | None] = mapped_column(Text, index=True)


class TdInvoiceLine(_Line, Base):
    """app.imports.invoice.InvoiceLine. vehicle_key from unit_name."""

    __tablename__ = "td_invoice_line"
    __table_args__ = {"schema": SCHEMA}

    period: Mapped[date] = mapped_column(Date)  # from the sheet name, or the upload for CSV
    invoice: Mapped[str | None] = mapped_column(Text)
    unit_name: Mapped[str | None] = mapped_column(Text)
    imei: Mapped[str | None] = mapped_column(Text)
    company: Mapped[str | None] = mapped_column(Text)
    service_name: Mapped[str | None] = mapped_column(Text)
    hours_month: Mapped[float | None] = mapped_column(Float)
    active_hours: Mapped[float | None] = mapped_column(Float)
    active_time_pct: Mapped[float | None] = mapped_column(Float)
    start_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AxAgreementLine(_Line, Base):
    """app.imports.ax.AxLine, after de-duplication. vehicle_key from vehicle_plate."""

    __tablename__ = "ax_agreement_line"
    __table_args__ = (
        UniqueConstraint("batch_id", "agreement", "line_no"),
        {"schema": SCHEMA},
    )

    ax_entity: Mapped[str] = mapped_column(Text)
    ax_entity_label: Mapped[str | None] = mapped_column(Text)
    contract_code: Mapped[str | None] = mapped_column(Text)
    project_group: Mapped[str | None] = mapped_column(Text)
    project_code: Mapped[str | None] = mapped_column(Text)
    project_name: Mapped[str | None] = mapped_column(Text)
    customer_code: Mapped[str | None] = mapped_column(Text)
    billing_customer_code: Mapped[str | None] = mapped_column(Text)
    billing_customer_name: Mapped[str | None] = mapped_column(Text)
    agreement: Mapped[str | None] = mapped_column(Text)
    line_no: Mapped[str | None] = mapped_column(Text)
    job_number: Mapped[str | None] = mapped_column(Text)
    vehicle_description: Mapped[str | None] = mapped_column(Text)
    vehicle_plate: Mapped[str | None] = mapped_column(Text)
    serial: Mapped[str | None] = mapped_column(Text)
    sim: Mapped[str | None] = mapped_column(Text)
    network_provider: Mapped[str | None] = mapped_column(Text)
    service: Mapped[str | None] = mapped_column(Text)
    service_description: Mapped[str | None] = mapped_column(Text)
    line_property: Mapped[str | None] = mapped_column(Text)  # ΧΡΕΩΣΗ / ΜΗ_ΧΡΕΩΣΗ
    quantity: Mapped[float | None] = mapped_column(Float)
    billing_frequency: Mapped[str | None] = mapped_column(Text)
    last_invoice_code: Mapped[str | None] = mapped_column(Text)
    last_invoice_date: Mapped[date | None] = mapped_column(Date)
    suspended: Mapped[str | None] = mapped_column(Text)
    postponed: Mapped[str | None] = mapped_column(Text)
    service_start: Mapped[date | None] = mapped_column(Date)
    service_end: Mapped[date | None] = mapped_column(Date)
    manager: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str | None] = mapped_column(Text)
    business_line: Mapped[str | None] = mapped_column(Text)
    product: Mapped[str | None] = mapped_column(Text)
    trans_type: Mapped[str | None] = mapped_column(Text)


class UnitSnapshotRow(_Line, Base):
    """app.imports.units.Unit. vehicle_key from unit_name."""

    __tablename__ = "unit_snapshot_row"
    __table_args__ = {"schema": SCHEMA}

    snapshot_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    company: Mapped[str | None] = mapped_column(Text)
    unit_name: Mapped[str | None] = mapped_column(Text)
    unit_group: Mapped[str | None] = mapped_column(Text)
    identifier: Mapped[str | None] = mapped_column(Text)
    last_data_received: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    unit_sim: Mapped[str | None] = mapped_column(Text)
    last_data_elapsed_days: Mapped[int | None] = mapped_column(Integer)
    tags: Mapped[str | None] = mapped_column(Text)
    product_type: Mapped[str | None] = mapped_column(Text)
    make: Mapped[str | None] = mapped_column(Text)
    product_info: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str | None] = mapped_column(Text)
    created_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    unit_model: Mapped[str | None] = mapped_column(Text)
    date_allocated: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


__all__ = [
    "AxAgreementLine",
    "ImportBatch",
    "ImportIssue",
    "TdInvoiceLine",
    "UnitSnapshotRow",
]
