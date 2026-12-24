"""The approved measures (ADR 0012): what users may count, and how each count may be split,
filtered and drawn. Pure: no database, no HTTP. The names and definitions are texts of the web app
(frontend/src/i18n, dashboards.kpi and dashboards.measure).

Adding a measure or a breakdown needs the owner's approval and an expected number worked out by
hand. A key is never renamed or used again; a measure no longer offered becomes "retired".
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Literal, get_args

from app.dimensions import BlankDimension, OutcomeName, Region, UnitStatus

Chart = Literal["number", "bar", "table"]
Sort = Literal["value_desc", "value_asc", "label"]
Dimension = Literal[
    "customer",
    "company",
    "product",
    "service",
    "region",
    "business_line",
    "unit_status",
    "outcome",
]


@dataclass(frozen=True, slots=True)
class Dim:
    key: Dimension
    several: bool  # a device can have more than one value, so the parts can exceed the total
    values: tuple[str, ...] | None  # None: looked up in the run

    @property
    def can_be_blank(self) -> bool:
        return self.key in get_args(BlankDimension)


DIMENSIONS: dict[str, Dim] = {
    d.key: d
    for d in (
        Dim("customer", False, None),
        Dim("company", False, None),
        Dim("product", False, None),
        Dim("service", True, None),
        Dim("region", False, get_args(Region)),
        Dim("business_line", True, ("41", "49")),
        Dim("unit_status", False, get_args(UnitStatus)),
        Dim("outcome", False, get_args(OutcomeName)),
    )
}
_ALL = tuple(DIMENSIONS)
_BUT_OUTCOME = tuple(d for d in _ALL if d != "outcome")


@dataclass(frozen=True, slots=True)
class Measure:
    key: str
    family: Literal["device", "ratio", "single"]  # which function of app.db.measures counts it
    unit: Literal["device", "percent", "customer", "ax_line", "unit", "case"]
    # The list with its rows: app.dimensions.DeviceListName, or one of another screen.
    list: str | None = None
    fixed_outcome: str | None = None
    breakdowns: tuple[str, ...] = ()
    filters: tuple[str, ...] = ()
    better: Literal["higher", "lower"] | None = None
    as_of: Literal["run", "today"] = "run"
    status: Literal["active", "retired"] = "active"
    replaced_by: str | None = None

    @property
    def by_month(self) -> bool:
        """Whether it can be shown for several months (ADR 0012, addendum of 2026-12-24)."""
        return self.family != "single"

    @property
    def charts(self) -> tuple[Chart, ...]:
        return ("number", "bar", "table") if self.breakdowns else ("number",)


def _unexplained(key: str) -> Measure:
    return Measure(
        key, "device", "device", key, "unexplained", _BUT_OUTCOME, _BUT_OUTCOME, better="lower"
    )


def _outcome(key: str) -> Measure:
    return Measure(key, "device", "device", None, key, _BUT_OUTCOME, _BUT_OUTCOME, better="lower")


def _single(key: str, unit: Literal["customer", "ax_line", "unit"]) -> Measure:
    return Measure(key, "single", unit, key, better="lower")


MEASURES: dict[str, Measure] = {
    m.key: m
    for m in (
        Measure("devices", "device", "device", None, None, _ALL, _ALL),
        Measure("td_devices", "device", "device", "invoiced", None, _ALL, _ALL),
        Measure("matched", "device", "device", "matched", None, _ALL, _ALL, better="higher"),
        _outcome("unexplained"),
        _outcome("ended_line_still_invoiced"),
        _outcome("ax_only"),
        _unexplained("new_unexplained"),
        _unexplained("stuck_unexplained"),
        _unexplained("silent_unexplained"),
        Measure(
            "probable_swaps", "device", "device", "probable_swaps", None, _ALL, _ALL, better="lower"
        ),
        # Its list holds the devices that are not matched: the ones to work on.
        Measure("match_pct", "ratio", "percent", "unmatched", filters=_ALL, better="higher"),
        _single("customers_gap", "customer"),
        _single("overdue_lines", "ax_line"),
        _single("active_not_billed", "unit"),
        Measure("open_cases", "single", "case", "live_cases", better="lower", as_of="today"),
    )
}

Refusal = Literal[
    "breakdown_not_allowed",
    "filter_not_allowed",
    "never_blank",
    "outcome_fixed_by_measure",
    "chart_needs_split",
    "chart_needs_no_split",
    "already_filtered",
    "blank_and_value",
    "months_not_allowed",
    "chart_needs_no_months",
    "months_split_needs_table",
]


def refusal(
    m: Measure,
    split: str | None,
    filters: Mapping[str, str],
    blank: Collection[str],
    chart: str | None,
    months: int | None = None,
) -> Refusal | None:
    """Why this combination is not offered, or None. The web app has a text for each reason."""
    used = {*filters, *blank}
    if m.fixed_outcome and "outcome" in {split, *used}:
        return "outcome_fixed_by_measure"
    if split is not None and split not in m.breakdowns:
        return "breakdown_not_allowed"
    if used - set(m.filters):
        return "filter_not_allowed"
    if any(not DIMENSIONS[b].can_be_blank for b in blank):
        return "never_blank"
    if set(filters) & set(blank):
        return "blank_and_value"
    if split in used:
        return "already_filtered"
    if months is not None:
        if not m.by_month:
            return "months_not_allowed"
        if chart == "number":
            return "chart_needs_no_months"
        return "months_split_needs_table" if split is not None and chart == "bar" else None
    if split is None and chart not in (None, "number"):
        return "chart_needs_split"
    if split is not None and chart == "number":
        return "chart_needs_no_split"
    return None
