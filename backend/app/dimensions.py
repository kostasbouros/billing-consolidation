"""Values a device filter accepts, shared by the device grid (app/api/v1/results.py) and the widget
catalogue (app/dashboards), so a widget and the grid accept the same filters."""

from typing import Literal

OutcomeName = Literal[
    "matched_id",
    "matched_vehicle",
    "routes",
    "template",
    "standby",
    "once",
    "ended_line_still_invoiced",
    "unexplained",
    "ax_only",
    "inactive_not_billed",
    "own_category",
]
Region = Literal["greece", "international"]
UnitStatus = Literal["Active", "Inactive", "not_in_listing"]
UnexplainedGroup = Literal["company_in_ax", "company_not_in_ax"]
# The dimensions a device can have no value for. A separate filter, not a special value such as
# "(blank)", which could one day be a real product's name. No unit status is not_in_listing.
BlankDimension = Literal[
    "company", "product", "service", "region", "business_line", "category", "distributor"
]

# The device lists behind the KPI cards (app.db.kpi_lists).
DeviceListName = Literal[
    "in_figures",
    "invoiced",
    "matched",
    "unmatched",
    "new_unexplained",
    "resolved_unexplained",
    "stuck_unexplained",
    "silent_unexplained",
    "probable_swaps",
]
