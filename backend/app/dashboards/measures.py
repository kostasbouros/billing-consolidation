"""The approved measures (ADR 0012): what users may count, and how each count may be split,
filtered and drawn. Pure: no database, no HTTP. The names and definitions are texts of the web app
(frontend/src/i18n, dashboards.kpi and dashboards.measure).

Adding a measure needs the owner's approval and an expected number worked out by hand. It can be
split and filtered by its approved dimensions and by the columns of the files it is counted from
(app.dashboards.fields, ADR 0014). A key is never renamed or used again; a measure no longer
offered becomes "retired".
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Literal, get_args

from app.dashboards.fields import FIELDS, can_be_blank
from app.dashboards.periods import Change
from app.dimensions import OutcomeName, Region, UnitStatus

Chart = Literal["number", "bar", "table"]
Sort = Literal["value_desc", "value_asc", "label", "label_desc", "change_desc", "change_asc"]
Dimension = Literal[
    "customer",
    "company",
    "product",
    "service",
    "region",
    "business_line",
    "unit_status",
    "outcome",
    "category",
    "distributor",
]


@dataclass(frozen=True, slots=True)
class Dim:
    key: str  # a Dimension, or in SPLITS also a column of a file
    several: bool  # a device can have more than one value, so the parts can exceed the total
    values: tuple[str, ...] | None  # None: looked up in the run

    @property
    def can_be_blank(self) -> bool:
        return can_be_blank(self.key)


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
        Dim("category", False, None),  # one that users made (ADR 0016)
        Dim("distributor", False, None),  # of the 3DTracking file it came from (ADR 0017)
    )
}
# Everything a count can be split or filtered by; Measure.splits and .takes say which it allows.
SPLITS: dict[str, Dim] = {
    **DIMENSIONS,
    **{f.key: Dim(f.key, f.several, None) for f in FIELDS.values()},
}
_ALL = tuple(DIMENSIONS)
_BUT_OUTCOME = tuple(d for d in _ALL if d != "outcome")


@dataclass(frozen=True, slots=True)
class Measure:
    key: str
    # Which function counts it: app.db.measures, or for "agreement" app.db.connections.
    family: Literal["device", "ratio", "single", "agreement"]
    unit: Literal[
        "device", "percent", "customer", "ax_line", "unit", "case", "connection", "subscription"
    ]
    # The list with its rows: app.dimensions.DeviceListName, or one of another screen.
    list: str | None = None
    fixed_outcome: str | None = None
    breakdowns: tuple[str, ...] = ()  # the dimensions; splits has the columns too
    filters: tuple[str, ...] = ()  # the dimensions; takes has the columns too
    better: Literal["higher", "lower"] | None = None
    as_of: Literal["run", "today"] = "run"
    status: Literal["active", "retired"] = "active"
    replaced_by: str | None = None

    @property
    def columns(self) -> tuple[str, ...]:
        """The columns of the files it is counted from."""
        if self.family == "agreement":  # its dimension product is the AX product already
            return tuple(k for k, f in FIELDS.items() if f.source == "ax" and k != "ax.product")
        return () if self.family == "single" else tuple(FIELDS)

    @property
    def splits(self) -> tuple[str, ...]:
        return (*self.breakdowns, *self.columns) if self.breakdowns else ()

    @property
    def takes(self) -> tuple[str, ...]:
        """What it can be filtered by."""
        return (*self.filters, *self.columns)

    @property
    def by_month(self) -> bool:
        """Whether it can be shown over time: months, years and growth (ADR 0012 and 0014)."""
        return self.family != "single"

    def adds_up(self, split: str | None) -> bool:
        """Whether the parts make the total. A connection can have lines on two products."""
        if self.family == "agreement":
            return split is None or self.unit == "subscription"
        return split is None or not SPLITS[split].several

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


def _agreement(key: str, unit: Literal["connection", "subscription"]) -> Measure:
    return Measure(
        key,
        "agreement",
        unit,
        breakdowns=("customer", "product", "business_line"),
        filters=("customer", "product", "business_line"),
        better="higher",
    )


MEASURES: dict[str, Measure] = {
    m.key: m
    for m in (
        Measure("devices", "device", "device", "in_figures", None, _ALL, _ALL),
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
        # From the agreements files alone, so a month needs no run (ADR 0014). They have no list.
        _agreement("connections", "connection"),
        _agreement("subscriptions", "subscription"),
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
    "sort_needs_change",
    "chart_needs_no_change",
    "change_split_needs_table",
]


def refusal(
    m: Measure,
    split: str | None,
    filters: Mapping[str, str],
    blank: Collection[str],
    chart: str | None,
    months: int | None = None,
    years: int | None = None,
    change: Change | None = None,
    sort: Sort = "value_desc",
) -> Refusal | None:
    """Why this combination is not offered, or None. The web app has a text for each reason."""
    used = {*filters, *blank}
    if m.fixed_outcome and "outcome" in {split, *used}:
        return "outcome_fixed_by_measure"
    if split is not None and split not in m.splits:
        return "breakdown_not_allowed"
    if used - set(m.takes):
        return "filter_not_allowed"
    if any(not SPLITS[b].can_be_blank for b in blank):
        return "never_blank"
    if set(filters) & set(blank):
        return "blank_and_value"
    if split in used:
        return "already_filtered"
    if change is None and sort in ("change_desc", "change_asc"):
        return "sort_needs_change"
    if (months, years, change) != (None, None, None):
        if not m.by_month:
            return "months_not_allowed"
        alone = months is None and years is None
        if chart == "number":
            return "chart_needs_no_change" if alone else "chart_needs_no_months"
        if split is not None and chart == "bar":
            return "change_split_needs_table" if alone else "months_split_needs_table"
        return None
    if split is None and chart not in (None, "number"):
        return "chart_needs_split"
    if split is not None and chart == "number":
        return "chart_needs_no_split"
    return None
