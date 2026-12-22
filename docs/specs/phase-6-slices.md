# Phase 6 slices

The order in which `docs/specs/phase-6.json` is built. Each slice is test-first and merged by PR once
CI is green. The spec holds the acceptance criteria; this file holds only the order and the decisions
taken while slicing.

## In progress
1. Dashboard API and permissions (branch `phase-6-dashboard-api`; plan
   `docs/superpowers/plans/2026-12-22-phase-6-slice-1-dashboard-api.md`).

## To do
2. Translation layer and app frame.
3. Imports screen.
4. Dashboard screen.
5. Reconciliation, Customers and Devices screens.
6. Trends screen, Playwright with axe, the scroll check, records.

## Slice 1 decisions (2026-12-22)
- The KPI card has a `devices` KPI (every device of the run, both sides), so a widget count equals the
  device grid's one for one; the default layout keeps the plan's six KPIs.
- `active_not_billed` can't be filtered (an active-units finding has no device dimensions): a filtered
  one answers `invalid`.
- The top-customers gap is worked out from the filtered devices (unexplained minus AX only), so it
  equals `customer_result.gap` when unfiltered and follows the filters otherwise.
- Saving onto the system default while a personal copy exists answers 409; reset on another dashboard
  answers 409; the default and personal copies can't be shared.
- The device filter values (`OutcomeName`, `Region`, `UnitStatus`) live in `app/dimensions.py`, shared by
  the grid and the catalogue.
