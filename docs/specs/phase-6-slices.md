# Phase 6 slices

The order in which `docs/specs/phase-6.json` is built. Each slice is test-first and merged by PR once
CI is green. The spec holds the acceptance criteria; this file holds only the order and the decisions
taken while slicing.

## Done
1. Dashboard API and permissions (PR #26; plan
   `docs/superpowers/plans/2026-12-22-phase-6-slice-1-dashboard-api.md`).

## In progress
2. Translation layer and app frame (branch `phase-6-app-frame`; plan
   `docs/superpowers/plans/2026-12-22-phase-6-slice-2-app-frame.md`).

## To do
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

## Slice 2 decisions (2026-12-22)
- Owner: Greek is the default language; the audit log keeps UTC; every other time is Europe/Athens.
- The audit log keeps its `YYYY-MM-DD HH:MM:SS` UTC times (with seconds) rather than dd/MM/yyyy.
- Text the server sends (role names, permission descriptions, setting descriptions, problem titles)
  is shown as sent; only the web app's own text is translated.
- A month's run in the picker is the one with status `published`; a replaced run keeps its
  `published_at`, so the date is not used.
- The period picker is on the per-month screens only (Dashboards, Reconciliation, Customers, Devices,
  Trends), not on Imports or Administration.
- The `Esc`, `j` and `k` shortcuts move to slice 5, which has the drawers and grids they act on.
- The Greek strings are Claude's draft; the owner reviews them in `frontend/src/i18n/el.json`.
