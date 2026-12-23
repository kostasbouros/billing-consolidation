# Phase 6 slices

The order in which `docs/specs/phase-6.json` is built. Each slice is test-first and merged by PR once
CI is green. The spec holds the acceptance criteria; this file holds only the order and the decisions
taken while slicing.

## Done
1. Dashboard API and permissions (PR #26; plan
   `docs/superpowers/plans/2026-12-22-phase-6-slice-1-dashboard-api.md`).
2. Translation layer and app frame (PR #27; plan
   `docs/superpowers/plans/2026-12-22-phase-6-slice-2-app-frame.md`).
3. Imports screen (PR #28; plan
   `docs/superpowers/plans/2026-12-22-phase-6-slice-3-imports-screen.md`).
4. Dashboard screen (PR #29; plan
   `docs/superpowers/plans/2026-12-22-phase-6-slice-4-dashboard-screen.md`).
5. Reconciliation, Customers and Devices screens (PR #30; plan
   `docs/superpowers/plans/2026-12-22-phase-6-slice-5-analysis-screens.md`).

## In progress
6. Trends screen, Playwright with axe, the scroll check, records (branch `phase-6-trends-and-e2e`;
   plan `docs/superpowers/plans/2026-12-22-phase-6-slice-6-trends-and-e2e.md`).

## To do
Nothing after slice 6.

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

## Slice 3 decisions (2026-12-22)
- Owner approved the plan's calls: one upload per file (each CSV its own business line and
  Idempotency-Key), progress in stages read from the batch (fetch can't report bytes sent), the
  Imports screen's own month list (every opened month; default the newest not locked), "Confirm and
  replace" as one action, lock and unlock left as API actions.
- The month's imports are loaded once by the screen and shared by the history, preview and strip.
- The single-file upload is tested in Vitest's Node environment: jsdom's File can't be sent in a
  fetch Request under Vitest. The dropzone takes the upload function as a prop for its tests.
- The status strip needs `runs:read`; the original's download is a plain link to the API path.

## Slice 4 decisions (2026-12-22)
- Owner approved react-grid-layout 3.1.0 and asked that the whole interface be React: widgets,
  charts (SVG drawn by React components, no D3 or direct DOM drawing), dialogs and the grid.
- Owner chose a grantees endpoint for sharing (`GET /dashboards/grantees`, `dashboards:share`): the
  other active users' id and name (no e-mail) and the roles, so Analysts and Viewers can pick whom to
  share with.
- Drill-down only where the device grid gives the same count: outcome KPIs, all devices, bar segments,
  customer rows and matrix rows (unit status, with outcome unexplained). Not "3DT invoiced devices",
  "Matched" or active units (the grid can't filter the invoice side), and not the matched_vehicle
  segment (the grid lists both sides: 8 + 7 on the fixture run; pinned by a backend test).
- Layouts can be changed by buttons as well as by dragging (react-grid-layout has no keyboard
  support); the library's English-named resize slider is hidden from screen readers.
- Delete and Reset ask in the page, not in a browser dialog. The share panel is in the page too.
- The sidebar re-reads its dashboard list on a window event after copy, delete, reset and a save that
  made a copy.
- Amber (`--warn`) joins the status colours; every colour has a text label beside it.

## Slice 5 decisions (2026-12-22)
- Owner approved @tanstack/react-virtual 3.15.4 (brings @tanstack/virtual-core 3.22.2) for the
  device grid.
- Owner chose to sort on screen: the paged lists (Active-units check, Overdue billing, Probable swaps,
  Customers) load every page first, then sort and filter in the browser. No server sort parameter.
- The export takes no filters, so Products, Services and Probable swaps export the run's workbook;
  Unexplained, Active-units check, Overdue billing and Customers export their own CSV.
- A customer key can be listed twice (from AX and from the invoice side); its drawer keeps only the
  devices of its own side, so its count equals the row's.
- The Devices filter bar has the eight dashboard dimensions; probable swaps have their own
  Reconciliation tab. Business line choices are 41 and 49.
- Drawers are side panels in the page: Esc or Close shuts them and focus goes back. j and k move the
  selected row (not while typing); with the device drawer open they move it to the next device.

## Slice 6 decisions (2026-12-22)
- Owner approved @playwright/test 1.66.1 (brings playwright 1.66.1 and a Chromium download) and
  @axe-core/playwright 4.14.1 (brings axe-core 4.14.1), test-only, and a CI job that runs both
  browser tests against the Docker stack.
- Owner chose "load all, time the jump" for the scroll target: Devices loads every page in the
  background, and the scroll check serves 18,000 devices from a stand-in API, prints the loading
  time, then times End (last row within 1 s, fewer than 100 rows drawn). First local numbers: loaded
  in 2.0-2.6 s, last row 21-33 ms after End.
- The e2e users are made through the API by the seeded Administrator (credentials from the shell);
  their passwords are random per run. The TOTP code comes from a small RFC 6238 helper (Web Crypto,
  no @types/node), always from a step newer than the last used, since the server refuses a reused
  step.
- The acceptance card is "All devices" for customer 542655552: it has a hand-counted value (44) as
  well as equalling the grid. The Analyst adds it to a copy of the default, because a personal copy
  of the default can't be shared; Reset is tested on a separate edit of the default.
- axe found two serious problems, both fixed: overflowing widgets the keyboard couldn't scroll, and
  links in the browser's default blue on the dark surface.
- The Trends comparison offers only months with a run. Its customer lists count unexplained
  devices, from each run's customer rows: "new unexplained" had none and now has some, "resolved"
  the reverse. The gap (unexplained minus AX only) was not used, since a customer can still have
  unexplained devices when its gap falls to 0. Device moves come from the compare endpoint.
