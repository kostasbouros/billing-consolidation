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
]
Region = Literal["greece", "international"]
UnitStatus = Literal["Active", "Inactive", "not_in_listing"]

# The device lists behind the team KPIs (app.db.kpi_lists).
DeviceListName = Literal[
    "unmatched",
    "new_unexplained",
    "resolved_unexplained",
    "stuck_unexplained",
    "silent_unexplained",
    "probable_swaps",
]
