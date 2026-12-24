# 0006. Per-user dashboards from a fixed widget catalogue

- Status: accepted; the "fixed catalogue" part is superseded by [0012](0012-dashboards-from-approved-measures.md)
- Date: 2026-12-20

## Context
The owner wants each user to set up their own dashboards, share them, and copy dashboards others have shared. Letting users write free queries or formulas would allow numbers that disagree with the reconciliation, and could reach data a user isn't allowed to see.

## Decision
We will offer a fixed catalogue of widget types, each with a versioned config schema. Filters are limited to these dimensions: customer, company, product, service, region, business line, unit status and outcome. Widget data comes from the same queries as the device and customer grids, and is always computed with the viewer's permissions.

Dashboards are owned by a user and can be shared read-only with named users or roles; anyone who can see one can copy it. The plan's section 7.2 layout is the system default: a user's first edit saves their own copy, and "Reset" returns to the default. This is built in Phase 6.

## Consequences
- A widget's number always equals the matching filtered grid, and sharing never widens access.
- Users can't build their own measures; new widget types need a release.
- Stored layouts need a data migration when a widget schema changes. A retired widget type shows a placeholder instead of breaking the page.
- One new front-end dependency (react-grid-layout), to be approved in Phase 6.

## Addendum (2026-12-22, Phase 6 slice 1)
- Permissions: `dashboards:read` (every role), `dashboards:create` and `dashboards:share` (Administrator, Billing manager, Analyst, Viewer), `dashboards:edit_default` (Administrator). The Auditor reads only.
- A user's save of the system default creates their personal copy (`is_default_copy`, at most one per user), shown in place of the default; "Reset" deletes it. Saving onto the default again while a copy exists answers 409. The default and personal copies can't be shared; copy them first.
- Widget data answers `retired` for a type or version the catalogue no longer has, and `invalid` for a config that doesn't validate, without failing the other widgets.
- A dashboard shared by a user who is later deactivated stays visible, read-only, to its grantees.

## Addendum (2026-12-22, Phase 6 slices 4-6)
- Built as decided: the seven catalogue widgets drawn in SVG with their numbers in text, the plan 7.2 default, a personal copy of the default on a user's first save, Reset, copy, and read-only sharing with users or roles (`GET /dashboards/grantees` gives names, no e-mails). Only a dashboard of one's own can be shared.
- A widget, segment or row opens Devices with the same filters only where the grid would show the same count; the vehicle-match bar segment and the "3DT invoiced devices" card are not links, because their counts are taken on the invoice side.
- The Playwright acceptance test proves the decision end to end: a KPI card filtered to one customer shows 44 for the fixtures (hand-counted) and the device grid behind it loads 44.
- Each widget is a named region the keyboard can reach, so one that overflows its cell can be scrolled (found by axe).

## Addendum (2026-12-23, team KPIs)
- Eight KPIs join the `kpi_card` widget: `match_pct`, `new_unexplained` (with the number resolved), `stuck_unexplained`, `silent_unexplained`, `overdue_lines`, `customers_gap`, `open_cases` (with the number past the due date) and `probable_swaps`. Counts only; no euro figures (ADR 0001).
- A card's number and its list come from the same clauses (`app/db/kpi_lists.py`), so they cannot differ. Device lists are `GET /runs/{id}/devices?list=`. `overdue_lines`, `customers_gap` and `open_cases` don't count devices, so they take no filters.
- "Previous month" is the published run of the latest earlier month. New: unexplained now, not then. 2+ months: unexplained in both. Resolved: unexplained then, not now, including devices that left the invoice; that list shows the earlier month's rows. Without an earlier published month there is no value (a dash), not zero.
- Silent means no data for more than `silent_unit_days`. Overdue counts the kind `overdue` only. Cases are counted as they stand today, whatever month is on screen, so that card shows no change.
- Four ready-made dashboards (Sales, Support, Implementation, Management; `dashboard.team`) are visible to every role. Anyone who may create dashboards can copy them; nobody edits, shares or deletes them. The default dashboard is unchanged.
- New role Operations: a Viewer plus `lists:export`, the right to download one KPI's list as xlsx (`POST /runs/{id}/list-exports`, audited as `export.create`). Fetching such a file needs the same right, so an export number is no way round it. Administrator, Billing manager and Analyst hold it too.
- Case counts are shown to roles without `cases:read`; the case list still answers 403 to them.

## Addendum (2026-12-24, connections)
- Three widgets without settings join the catalogue: `connections_by_product`, `connections_b2b` and `connections_b2c`, and a fifth ready-made dashboard, Connections, holds them. Counts only (ADR 0001).
- Owner's definitions: a connection is a unique AX Job Number, a subscription is one line, every line counts, and B2C is WITH U CAR and WITH U MOTO. Changing any of these needs a release.
- The monthly tables read each earlier month's published run, or, without one, its confirmed agreements files. So every role that may open a published run also sees these totals for months not yet run; no name, plate or customer is shown.
