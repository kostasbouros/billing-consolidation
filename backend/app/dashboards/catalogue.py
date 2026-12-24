"""The widget catalogue (plan 6.6, 7.2; ADR 0006).

A fixed set of widget types, each with a version and a config model. Filters are limited to the
eight dimensions of ADR 0006 and take the same values as the device grid's query parameters.
There are no user-defined measures. A stored widget whose type or version is not here is
'retired': the page shows a placeholder instead of breaking.
"""

from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.dimensions import OutcomeName, Region, UnitStatus

DIMENSIONS = (
    "customer",
    "company",
    "product",
    "service",
    "region",
    "business_line",
    "unit_status",
    "outcome",
)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Filters(_Strict):
    customer: str | None = None
    company: str | None = None
    product: str | None = None
    service: str | None = None
    region: Region | None = None
    business_line: str | None = None
    unit_status: UnitStatus | None = None
    outcome: OutcomeName | None = None


Kpi = Literal[
    "devices",
    "td_devices",
    "matched",
    "unexplained",
    "ended_line_still_invoiced",
    "ax_only",
    "active_not_billed",
    # The team KPIs: app.db.kpi_lists.
    "match_pct",
    "new_unexplained",
    "stuck_unexplained",
    "silent_unexplained",
    "overdue_lines",
    "customers_gap",
    "open_cases",
    "probable_swaps",
]


class KpiCard(_Strict):
    kpi: Kpi
    filters: Filters = Filters()


class Filtered(_Strict):
    filters: Filters = Filters()


class NoConfig(_Strict):
    pass


class TopCustomers(_Strict):
    n: int = Field(10, ge=1, le=50)
    filters: Filters = Filters()


class DeviceList(_Strict):
    limit: int = Field(20, ge=1, le=200)
    filters: Filters = Filters()


@dataclass(frozen=True, slots=True)
class WidgetType:
    name: str
    version: int
    config: type[BaseModel]
    dimensions: tuple[str, ...]


NOT_FILTERED = (
    "trend_12m",
    "import_status",
    # app.db.connections
    "connections_by_product",
    "connections_b2b",
    "connections_b2c",
)


def _types() -> dict[str, WidgetType]:
    filtered: dict[str, type[BaseModel]] = {
        "kpi_card": KpiCard,
        "outcome_bar": Filtered,
        "top_customers_by_gap": TopCustomers,
        "unexplained_matrix": Filtered,
        "device_list": DeviceList,
    }
    out = {n: WidgetType(n, 1, model, DIMENSIONS) for n, model in filtered.items()}
    out |= {n: WidgetType(n, 1, NoConfig, ()) for n in NOT_FILTERED}
    return out


WIDGETS: dict[str, WidgetType] = _types()


class UnknownWidget(Exception):  # noqa: N818 - reads as the condition, like KeyError
    """A widget type or version the catalogue does not have (retired or never existed)."""


def validate_widget(type_: str, version: int, config: dict[str, Any]) -> BaseModel:
    """The config as its model; UnknownWidget or pydantic.ValidationError if it is not valid."""
    widget = WIDGETS.get(type_)
    if widget is None or widget.version != version:
        raise UnknownWidget(f"{type_} v{version}")
    return widget.config.model_validate(config)


def _widget(
    id_: str, type_: str, config: dict[str, Any], x: int, y: int, w: int, h: int
) -> dict[str, Any]:
    return {
        "id": id_,
        "type": type_,
        "version": 1,
        "config": config,
        "x": x,
        "y": y,
        "w": w,
        "h": h,
    }


_KPIS = (
    "td_devices",
    "matched",
    "unexplained",
    "ended_line_still_invoiced",
    "ax_only",
    "active_not_billed",
)

# The system default dashboard (plan 7.2) on a 12-column grid. A row is 50 px less a 10 px gap; each
# widget is tall enough to show its whole content on a 1440 px wide screen. A change here needs a
# migration for the databases already seeded (0013 is an example).
DEFAULT_LAYOUT: dict[str, Any] = {
    "widgets": [
        *(_widget(f"kpi-{k}", "kpi_card", {"kpi": k}, 2 * i, 0, 2, 3) for i, k in enumerate(_KPIS)),
        _widget("outcome-bar", "outcome_bar", {}, 0, 3, 12, 7),
        _widget("trend", "trend_12m", {}, 0, 10, 7, 9),
        _widget("top-customers", "top_customers_by_gap", {"n": 10}, 7, 10, 5, 9),
        _widget("unexplained", "unexplained_matrix", {}, 0, 19, 6, 4),
        _widget("imports", "import_status", {}, 6, 19, 6, 4),
    ]
}


def _team(*kpis: str) -> dict[str, Any]:
    w = 12 // len(kpis)
    return {
        "widgets": [
            _widget(f"kpi-{k}", "kpi_card", {"kpi": k}, w * i, 0, w, 4) for i, k in enumerate(kpis)
        ]
    }


# The ready-made dashboards every role can open and copy, but nobody edits: team -> name, layout.
# Seeded by app.db.seed; the web app shows the name in the reader's language.
TEAM_DASHBOARDS: dict[str, tuple[str, dict[str, Any]]] = {
    "sales": ("Sales", _team("overdue_lines", "customers_gap", "new_unexplained")),
    "support": ("Support", _team("silent_unexplained", "stuck_unexplained", "open_cases")),
    "implementation": (
        "Implementation",
        _team("probable_swaps", "new_unexplained", "active_not_billed"),
    ),
    "management": (
        "Management",
        _team("match_pct", "new_unexplained", "customers_gap", "open_cases"),
    ),
    "connections": (
        "Connections",
        {
            "widgets": [
                _widget("by-product", "connections_by_product", {}, 0, 0, 12, 10),
                _widget("b2b", "connections_b2b", {}, 0, 10, 6, 11),
                _widget("b2c", "connections_b2c", {}, 6, 10, 6, 11),
            ]
        },
    ),
}
