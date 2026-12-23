# Phase 6 slice 6: Trends screen, Playwright with axe, the scroll check, records — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Finish Phase 6: the Trends screen, Devices loading every page in the background, the Playwright acceptance test with axe on every screen it visits, the 18,000-row scroll check, a CI job for them, and the phase records.

**Architecture:** Front end and CI only; no API or schema change. The Trends screen reads `GET /trends` and `GET /runs/{id}/compare/{other}` through the generated client. Playwright tests live in `frontend/e2e/` (`*.spec.ts`, outside Vitest). The acceptance test drives the docker compose stack with the anonymised fixtures; it creates its users through the API (the seeded Administrator signs in with a TOTP code computed in the test with Node's `crypto`, no extra package). The scroll check serves 18,000 generated devices from a stand-in for the API (`page.route`), so it needs no database.

**Tech Stack:** React 19, Vitest, and the two dev-only packages this slice adds: `@playwright/test` 1.66.1 (Microsoft, Apache-2.0; brings `playwright` 1.66.1 and downloads Chromium) and `@axe-core/playwright` 4.14.1 (Deque, MPL-2.0; brings `axe-core` 4.14.1).

**Spec:** `docs/specs/phase-6.json` (success scenario; must-haves "Trends screen", "Scroll target", "Playwright acceptance test", "Dependencies"; reject_if "axe reports a serious or critical violation"). Slices: `docs/specs/phase-6-slices.md`.

## Global Constraints

- Owner's choice (2026-12-22): Devices keeps loading pages in the background until every row is in; the scroll check waits for all 18,000, then jumps to the end: the last row shows within 1 s and the page holds fewer than 100 row elements. The test also prints how long loading took, for the owner.
- Only the approved packages, pinned in `package-lock.json`; the lockfile diff holds only them and their dependencies; a CLAUDE.md decision line names each.
- Playwright uses the anonymised fixtures in `backend/tests/fixtures/` and generated data only; no real files, no IMEIs or names in logs.
- The e2e reads `ADMIN_EMAIL` and `ADMIN_PASSWORD` from its environment (CI sets them; locally they come from the shell, never from reading `.env`). Base URL `E2E_BASE_URL`, default `http://localhost:5173`.
- Every visible string in el and en; the Greek guard covers Trends.
- axe: no violation of impact `serious` or `critical` on any screen the acceptance test visits, in light mode (and dark mode on the dashboard and Devices).

## Review Focus

1. **Trends with gaps:** months loaded from `dash_history.csv` (`history_loaded`, no run) have null fields; the chart shows a gap, not zero, and compare is offered only between months with a run. Test in Task 2.
2. **Background loading stops:** when the run or filters change, or the screen is left, no more pages are asked for the old load; a failed page stops the loop until Retry. Test in Task 1.
3. **TOTP at a step boundary:** the code the test computes can expire between computing and sending; the helper uses the current step and the server accepts the neighbouring step. Checked in Task 3 by running setup twice.
4. **An e2e that passes for the wrong reason:** the widget-versus-grid count check must compare two numbers read from the screen, not a number with itself. Task 4 breaks the query on purpose once and records that the test fails.
5. **axe on drawers and dialogs:** the drawer, share panel and settings form are only in the page while open; axe runs with them open too. Test in Task 4.

---

### Task 1: Devices loads every page in the background

**Files:**
- Modify: `frontend/src/devices/DevicesScreen.tsx`
- Test: `frontend/src/devices/DevicesScreen.test.tsx`

**Interfaces:**
- Consumes: `useDevicePages` (`rows`, `done`, `status`, `more`) from slice 5, unchanged.

DevicesScreen asks for the next page whenever the last one has answered (`status === "ready" && !done`), not only near the end of the scroll. The count line reads "N devices loaded · Loading more…" until done. Scrolling near the end still calls `more()` (no harm: one request at a time).

- [ ] **Step 1: Write the failing tests:** three pages are all asked for without any scrolling, and the last page's device is listed; a failed second page asks for no third page, and Retry carries on to the end; changing the filters while page 2 is pending asks for no page 3 of the old filters.
- [ ] **Step 2: Run** `npx vitest run src/devices/DevicesScreen.test.tsx` — Expected: FAIL on the first test (only one page asked).
- [ ] **Step 3: Implement** an effect on `[status, done, rows.length]` that calls `more()`.
- [ ] **Step 4: Run** `npm test` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): devices load every page in the background`

### Task 2: Trends screen

**Files:**
- Create: `frontend/src/trends/TrendsScreen.tsx`
- Modify: `frontend/src/dashboards/charts/TrendChart.tsx` (optional second bar series), `frontend/src/frame/Frame.tsx`, `frontend/src/i18n/{en,el}.json`, `frontend/src/i18n/greek.test.tsx`
- Test: `frontend/src/trends/TrendsScreen.test.tsx`, `frontend/src/dashboards/charts/charts.test.tsx`

**Interfaces:**
- Produces: `TrendChart` props gain `bars2?: (number | null)[]` via `TrendPoint.bars2?: number | null` and `bars2Label?: string`; the dashboard's trend widget passes neither and is unchanged.

The screen shows: the chart (match % as the line; 3DT only and AX only as two bars per month), a table of every KPI by month (the chart's text fallback), and a comparison: two month selects (default: the picked month and the month before, among months with a run), then `GET /runs/{a}/compare/{b}` listed as "New unexplained" (customers whose gap was null or ≤ 0 and is now > 0), "Resolved" (gap was > 0, now null or ≤ 0) and the outcome moves table (from, to, devices).

- [ ] **Step 1: Write the failing tests:** three trend points give three points and six bars; a `history_loaded` month with null `match_pct` draws no line point for it (a gap) and its table cell shows "—"; the comparison of a hand-written fixture pair lists C2 and C5 under New unexplained and C3 under Resolved; months without a run are not in the compare selects; no `runs:read` → the screen is not in the menu (existing frame test) and a 403 says so.
- [ ] **Step 2: Run** `npx vitest run src/trends src/dashboards/charts` — Expected: FAIL.
- [ ] **Step 3: Implement**; wire it in `Frame.tsx`; add Trends to the Greek guard.
- [ ] **Step 4: Run** `npm test` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): trends screen with the KPIs over time and a month-to-month comparison`

### Task 3: Playwright and axe set up, users made through the API

**Files:**
- Modify: `frontend/package.json` (scripts `e2e`, `e2e:scroll`; dev dependencies), `frontend/package-lock.json`, `frontend/vite.config.ts` (Vitest excludes `e2e/`), `frontend/eslint.config.*` if needed, `frontend/.gitignore` (`test-results/`, `playwright-report/`)
- Create: `frontend/playwright.config.ts`, `frontend/e2e/support/totp.ts`, `frontend/e2e/support/users.ts`, `frontend/e2e/support/axe.ts`, `frontend/e2e/support/totp.test.ts` (Vitest, runs in the normal suite)

**Interfaces:**
- Produces:
  - `totp(secretBase32: string, at: number): string` — RFC 6238, SHA-1, 6 digits, 30 s.
  - `setUpUsers(request: APIRequestContext): Promise<Record<"billing" | "analyst" | "viewer", { email: string; password: string }>>` — the Administrator signs in, enrols and confirms TOTP the first time (or signs in with a code after), creates the three users with roles `billing_manager`, `analyst`, `viewer` (codes as seeded), issues reset links and sets generated passwords. Idempotent: an existing user gets a fresh link.
  - `expectAccessible(page: Page, where: string): Promise<void>` — runs axe and fails listing every `serious` or `critical` violation with its rule and target.

- [ ] **Step 1: Write the failing test** `totp.test.ts`: the RFC 6238 SHA-1 test vector (secret `GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ`, time 59 → `287082`, time 1111111109 → `081804`), checked by hand against the RFC.
- [ ] **Step 2: Run** `npx vitest run e2e/support/totp.test.ts` — Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `totp.ts` with `node:crypto`; run the test — Expected: PASS.
- [ ] **Step 4: Install** `npm install -D @playwright/test@1.66.1 @axe-core/playwright@4.14.1`, then `npx playwright install chromium`. Check the lockfile adds only @playwright/test, playwright, playwright-core, @axe-core/playwright and axe-core.
- [ ] **Step 5: Write** `playwright.config.ts` (one Chromium project, `baseURL` from `E2E_BASE_URL`, traces on first retry, no retries locally, one in CI), `users.ts` and `axe.ts`.
- [ ] **Step 6: Run** a throwaway spec calling `setUpUsers` twice against a local stack started with generated `ADMIN_EMAIL`, `ADMIN_PASSWORD` and `TOTP_ENCRYPTION_KEY` in the shell under its own compose project name — Expected: both runs pass. Delete the throwaway spec.
- [ ] **Step 7: Run** `npm test`, `npm run lint`, `npm run typecheck` — Expected: clean (Vitest does not pick up `*.spec.ts`).
- [ ] **Step 8: Commit** `test(e2e): Playwright and axe set up; test users made through the API`

### Task 4: The acceptance test

**Files:**
- Create: `frontend/e2e/acceptance.spec.ts`
- Modify (only if axe finds serious or critical violations): the screen files concerned, each fix with a Vitest test where the behaviour is testable

The spec's success scenario, step by step, one `test.step` each, `expectAccessible` after each screen:
1. Billing manager signs in, opens a new month on Imports, drops `ax.xlsx`, `invoice_3dt.xlsx`, `unit_listing.xlsx` from `backend/tests/fixtures/`, reviews and confirms each, starts the run, waits for it to finish, publishes, opens Dashboards and sees the KPI row.
2. Analyst signs in, copies or edits their dashboard, adds a KPI card (unexplained) filtered to one customer from the fixtures, saves, reloads: the widget and its filter are unchanged. Reads the card's number, clicks it, reads the Devices count ("N devices loaded" once done): equal.
3. Analyst shares the dashboard with the Viewer role. Viewer signs in, opens it from "Shared with me": no Edit button; Copy makes their own.
4. Analyst resets their copy of the default: the default's widgets are back.
5. axe also on Reconciliation (each tab), Customers with the drawer open, Devices with the drawer open, Trends, Administration (as the Administrator), and the dashboard and Devices in dark mode.

- [ ] **Step 1: Write** the spec.
- [ ] **Step 2: Run** `npm run e2e` against the local stack — Expected: it runs to the end; any failure is a real defect or an axe violation, fixed in this task (axe fixes listed in the ledger).
- [ ] **Step 3: Prove it can fail:** break the widget query on purpose (make the KPI card count one more), run — Expected: FAIL at the count step; restore.
- [ ] **Step 4: Run** `npm run e2e`, `npm test` — Expected: PASS.
- [ ] **Step 5: Commit** `test(e2e): the Phase 6 acceptance scenario with axe on every screen` (and `fix(web): …` commits for any axe fixes, one per purpose)

### Task 5: The scroll check

**Files:**
- Create: `frontend/e2e/scroll.spec.ts`

The spec serves, through `page.route`, `GET /auth/me` (an Analyst), `GET /runs` (one published run), `GET /dashboards` (empty) and `GET /runs/{id}/devices` (18,000 devices with generated keys `SYN00001`…`SYN18000`, 200 per page, cursors `p1`…`p89`), and answers every other `/api/` call with 404. It opens `#/devices?period=2026-11&run=1`, waits for "18,000 devices loaded" without "Loading more", prints the loading time, presses End on the grid (focus a row, then End scrolls the list to the bottom), and checks `SYN18000` is visible within 1,000 ms and that fewer than 100 `[role=row]` elements exist, also at the end.

- [ ] **Step 1: Write the spec**; run `npm run e2e:scroll` — Expected: FAIL (End is not handled by the grid yet), unless the browser's own End on the focused scroller already moves it, in which case the timing assertion is what is under test.
- [ ] **Step 2: Implement** End and Home on the device grid (scroll to the last or first row and select it), with a Vitest test in `DevicesScreen.test.tsx` (End selects the last loaded row).
- [ ] **Step 3: Run** `npm run e2e:scroll` and `npm test` — Expected: PASS; note the printed numbers for the owner.
- [ ] **Step 4: Commit** `test(e2e): the 18,000-device scroll check; End and Home on the device grid`

### Task 6: CI job

**Files:**
- Modify: `.github/workflows/ci.yml`

A job `e2e` (needs backend and frontend, 25-minute timeout): the same generated `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `TOTP_ENCRYPTION_KEY` as the smoke job, `docker compose up -d --build --wait`, `npm ci` in `frontend`, `npx playwright install --with-deps chromium`, `npm run e2e` and `npm run e2e:scroll`, upload `playwright-report/` on failure, compose logs on failure, `docker compose down -v` always.

- [ ] **Step 1: Write** the job; check it with `npx --yes action-validator` only if already available, otherwise by reading it against the smoke job.
- [ ] **Step 2: Commit** `ci: run the Playwright acceptance test and the scroll check`

The job's first real run is on the pull request; its result goes in the PR.

### Task 7: Records

**Files:**
- Modify: `docs/decisions/0006-per-user-dashboards.md` (addendum: what Phase 6 built against the ADR), `CHANGELOG.md`, `README.md` (Trends, `npm run e2e` and `npm run e2e:scroll` with the environment they need), `CLAUDE.md` (decision line: the two packages, the scroll choice, how e2e users are made), `docs/specs/phase-6-slices.md` (slice 5 done, slice 6 decisions)

- [ ] **Step 1: Write** the records.
- [ ] **Step 2: Run** `npm run lint && npm run typecheck && npm test` — Expected: clean.
- [ ] **Step 3: Commit** `docs: Phase 6 slice 6 records and ADR 0006 addendum`

## Closing checks

- `npm run lint`, `npm run typecheck`, `npm test` — Expected: clean, all pass.
- `npm run e2e` and `npm run e2e:scroll` against the local stack — Expected: pass; scroll numbers noted.
- `cd ../backend && uv run pytest -q tests/unit` — Expected: pass; `git diff --stat main..HEAD -- backend` empty.
