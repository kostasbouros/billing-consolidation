# Phase 6 Slice 4: Dashboard Screen Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Dashboard screen: view a dashboard's widgets for the picked month, edit its layout and
widget filters, save, copy, share, reset, and click through to Devices with the widget's filters.

**Architecture:** One small backend endpoint (`GET /dashboards/grantees`) so any owner can pick a
person or role to share with. In the web app, `src/dashboards/` holds the data calls, pure layout
helpers, SVG charts, one view per widget type and the screen. react-grid-layout draws the grid when
it can measure its width; otherwise (and in jsdom) the widgets are listed in layout order. Every
layout change can also be made with buttons, so editing works by keyboard.

**Tech Stack:** FastAPI, SQLAlchemy, pytest (backend); React 19, TypeScript 5.9, react-grid-layout
3.1.0 (new), react-i18next, Vitest with testing-library and jsdom (web).

**Spec:** `docs/specs/phase-6.json` (must-haves "Dashboard screen (plan 7.2)", "Charts as SVG
components", "Dependencies"; the API must-haves are built in slice 1).

## Global Constraints

- Dependency: react-grid-layout 3.1.0 (react-grid-layout project, MIT; brings react-draggable 5.0.0
  and react-resizable 5.0.0, same authors, MIT). Pinned in package-lock.json; the lockfile diff holds
  only these three. A CLAUDE.md decision line names it with its maintainer.
- No chart library: the stacked bar and the trend line plus bars are SVG components; every segment
  labelled in text, with a table fallback for screen readers; status colours always with a text label.
- No euro fields (ADR 0001). Counts only.
- The generated client (`src/api/client.ts`) is the only way to call the API; after the backend
  change run `uv run python -m app.export_openapi > ../frontend/openapi.json` and `npm run gen:api`.
- Every endpoint declares `Depends(require("..."))`; the permission matrix gets a hand-written row.
- Every UI string in `src/i18n/en.json` and `el.json` (parity test); the Greek guard covers the screen.
- Dates dd/MM/yyyy in Europe/Athens, numbers el-GR, through `src/i18n/format.ts`.
- Front-end commands run from `C:/Claude_Apps/billing-consolidation/frontend` (capital C).

## Review Focus

1. A save answered 412 (someone else saved): the edits stay on screen, the message says so, and
   "Reload" replaces them only when the user asks.
2. A non-Administrator saving the default: the answer is a new personal copy with a new id; the
   address moves to it and the next save uses its ETag, not the default's.
3. Drill-down counts: a widget links to Devices only where the device grid's filters give the same
   count (outcome KPIs, `devices`, bar segments, customer rows); `td_devices` and `matched` are not
   links, because the grid can't filter on the invoice side.
4. A month with no published run (or no run in the address): widgets say so instead of loading forever
   or showing zeros; a 409 "no results" from widget-data reads the same.
5. A shared (read-only) dashboard and the Auditor (no `dashboards:create`): no edit, copy, share or
   reset controls appear, and none of their calls can be made from the screen.

---

### Task 1: Grantees endpoint (backend)

**Files:**
- Modify: `backend/app/api/v1/dashboards.py`, `backend/app/db/dashboards.py`
- Test: `backend/tests/api/test_dashboards_api.py`, `backend/tests/api/test_permission_matrix.py`
- Regenerate: `frontend/openapi.json`, `frontend/src/api/schema.d.ts`

**Interfaces:**
- Produces: `GET /api/v1/dashboards/grantees` (`dashboards:share`) →
  `GranteesOut { users: [{ id: int, display_name: str }], roles: [{ code: str, name: str }] }`.
  Users: active only, the caller left out, by display name. Roles: all, by name. No e-mails.

- [ ] **Step 1: Write the failing tests**: `test_grantees_list_active_users_without_emails_and_roles`
  (an Analyst sees the other active users' id and name, not their e-mail, not themselves, not a
  deactivated user; the five roles by name), `test_grantees_need_dashboards_share` (Auditor 403).
  Add the matrix row: `("GET", "/api/v1/dashboards/grantees", "dashboards:share")`.
  Also `test_outcome_bar_segments_equal_the_grid_by_outcome` (fixture run): for each outcome in the
  bar, its segment equals the length of `/runs/{id}/devices?outcome=…`. An outcome where they differ
  is listed in `drill.ts` as not drillable (ruling in the ledger), and the test pins that list.
- [ ] **Step 2: Run** `uv run pytest -q tests/api/test_dashboards_api.py -k grantees tests/api/test_permission_matrix.py`
  Expected: FAIL with 404 (route missing).
- [ ] **Step 3: Implement** the route (declared before `/{dashboard_id}` so it isn't read as an id)
  and `repo.grantees(db, user) -> tuple[list[tuple[int, str]], list[tuple[str, str]]]`.
- [ ] **Step 4: Run** the same command, then `uv run pytest -q tests/unit`, `uv run ruff check app tests`,
  `uv run mypy`. Expected: PASS, clean.
- [ ] **Step 5: Regenerate** the OpenAPI file and client; `npm run typecheck`. Expected: clean.
- [ ] **Step 6: Commit** `feat(api): people and roles a dashboard can be shared with`

### Task 2: Dependency and the dashboard data calls

**Files:**
- Modify: `frontend/package.json`, `frontend/package-lock.json`
- Create: `frontend/src/dashboards/api.ts`, `frontend/src/dashboards/api.test.ts`

**Interfaces:**
- Produces (all through `api` from `src/api/client.ts`; errors as `problemTitle`):
  - `type Dashboard = components["schemas"]["DashboardOut"]`, `type Widget = components["schemas"]["Widget"]`,
    `type WidgetType = components["schemas"]["WidgetTypeOut"]`, `type WidgetResult = components["schemas"]["WidgetResult"]`
  - `loadDashboard(id): Promise<{ ok: true; dashboard: Dashboard; etag: string } | { ok: false; status: number; message: string }>`
  - `saveDashboard(id, etag, patch: { name?: string; layout?: { widgets: Widget[] } })` → same shape (412 keeps `status: 412`)
  - `useWidgetData(runId: number | undefined, widgets: Widget[]): { results?: Record<string, WidgetResult>; error?: "noRun" | "noResults" | "unreachable" }`
    (one POST per change of run or widget list; a 409 is `noResults`; no run is `noRun`)

- [ ] **Step 1: Install** `npm install react-grid-layout@3.1.0`; check the lockfile adds only
  react-grid-layout, react-draggable and react-resizable. Expected: `npm ls react-grid-layout` shows 3.1.0.
- [ ] **Step 2: Write the failing tests**: load reads the ETag header; save sends `If-Match` with it and
  returns the new ETag; a 412 comes back as `{ ok: false, status: 412 }` with the server's title;
  `useWidgetData` posts the widgets' id, type, version and config (not x/y/w/h), maps a 409 to
  `noResults`, asks nothing without a run.
- [ ] **Step 3: Run** `npx vitest run src/dashboards/api.test.ts`. Expected: FAIL, module missing.
- [ ] **Step 4: Implement** `api.ts`.
- [ ] **Step 5: Run** it again, then `npm test`. Expected: PASS.
- [ ] **Step 6: Commit** `feat(web): dashboard data calls` (with the dependency).

### Task 3: SVG charts

**Files:**
- Create: `frontend/src/dashboards/charts/StackedBar.tsx`, `TrendChart.tsx`, `charts.test.tsx`

**Interfaces:**
- Produces: `StackedBar({ segments: { key: string; label: string; value: number; tone: Tone }[]; onSegment?: (key) => void; label: string })`,
  `TrendChart({ points: { period: string; line: number | null; bars: number | null }[]; lineLabel; barsLabel; label })`.
  `Tone = "ok" | "warn" | "bad" | "info" | "muted"` mapped to the plan 7.4 status colours (CSS variables).

- [ ] **Step 1: Write the failing tests**: segments 30/10/60 get widths 30%, 10%, 60% (hand-worked);
  a zero segment draws nothing but stays in the table; each segment's accessible name is
  "label: count"; clicking a segment calls `onSegment(key)`; the table fallback lists every value;
  the trend draws one point per month with a value and leaves a gap for `null`.
- [ ] **Step 2: Run** `npx vitest run src/dashboards/charts`. Expected: FAIL, modules missing.
- [ ] **Step 3: Implement** both components (viewBox in percent; a visually hidden `<table>`; segment
  buttons when `onSegment` is given).
- [ ] **Step 4: Run** again. Expected: PASS. Add the tone colours to `contrast.test.ts` pairs; run it.
- [ ] **Step 5: Commit** `feat(web): stacked bar and trend charts in SVG`

### Task 4: Widget views and drill-down

**Files:**
- Create: `frontend/src/dashboards/widgets/` (`WidgetView.tsx` dispatching on type; `KpiCard.tsx`,
  `OutcomeBar.tsx`, `Trend.tsx`, `TopCustomers.tsx`, `UnexplainedMatrix.tsx`, `ImportStatus.tsx`,
  `DeviceList.tsx`), `frontend/src/dashboards/drill.ts`, tests beside them

**Interfaces:**
- Consumes: Task 2 types, Task 3 charts, `buildRoute` from `src/route.ts`.
- Produces: `WidgetView({ widget: Widget; result?: WidgetResult; period?: string; run?: number })`;
  `drillFilters(widget: Widget, extra?: Record<string, string>): Record<string, string> | null`
  (null: no grid filter gives the same count).

- [ ] **Step 1: Write the failing tests**:
  - `drillFilters`: KPI `unexplained` with `{region: "greece"}` → `{region: "greece", outcome: "unexplained"}`;
    `devices` → its filters; `td_devices`, `matched`, `active_not_billed` → null; a bar segment adds
    its outcome; a top-customers row adds `customer`; a widget's own outcome filter is not overwritten
    by a different segment (→ null).
  - Views: KPI shows value in el-GR format and the change vs the previous run ("+3", "−2", none when
    there is no previous run); `matched` also shows the percent; a drillable card is a link to
    `#/devices?period=…&run=…&…filters`; `retired` shows "Widget no longer available"; `invalid`
    shows "This widget's settings are not valid"; the import status lists the three sources.
- [ ] **Step 2: Run** `npx vitest run src/dashboards/widgets src/dashboards/drill`. Expected: FAIL.
- [ ] **Step 3: Implement** the views and `drill.ts`; strings under `dashboards.widget.*`.
- [ ] **Step 4: Run** again, then `npm test`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): dashboard widgets with drill-down to devices`

### Task 5: Dashboard screen, view mode

**Files:**
- Create: `frontend/src/dashboards/DashboardScreen.tsx`, `DashboardGrid.tsx`, `layout.ts`, tests
- Modify: `frontend/src/frame/Frame.tsx` (the dashboards screen replaces its placeholder)

**Interfaces:**
- Consumes: Tasks 2 and 4.
- Produces: `DashboardScreen({ me })` for `#/dashboards` (the list's `kind: "default"` entry) and
  `#/dashboards/{id}`; `DashboardGrid({ widgets, editing, onChange, render })`;
  `layout.ts`: `ordered(widgets)` (by y, then x), `move(widgets, id, dx, dy)`, `resize(widgets, id, dw, dh)`
  (clamped to 12 columns, width ≥ 1, height ≥ 1), `add(widgets, type, version)` (at the bottom, a
  fresh id), `remove(widgets, id)`.

- [ ] **Step 1: Write the failing tests**: `layout.ts` cases with hand-worked positions (move past the
  right edge stays at column 12 − w; resize below 1 stays 1); the screen shows the default for
  `#/dashboards`, the named one for `#/dashboards/7`, "Dashboard not found" for a 404, each widget
  with its data for the route's run, "No published run for this month" without a run, and a
  refreshed load when the period picker changes the run.
- [ ] **Step 2: Run** `npx vitest run src/dashboards`. Expected: FAIL.
- [ ] **Step 3: Implement**. `DashboardGrid` uses `useContainerWidth`; until `mounted` (and in jsdom)
  it renders the widgets as a list in `ordered` order. Read-only grids are static.
- [ ] **Step 4: Run** again, then `npm test`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): dashboard screen with its widgets for the month`

### Task 6: Edit and save

**Files:**
- Create: `frontend/src/dashboards/EditBar.tsx`, `WidgetSettings.tsx`, tests
- Modify: `DashboardScreen.tsx`, `DashboardGrid.tsx`

**Interfaces:**
- Consumes: `saveDashboard`, `layout.ts`, the catalogue (`GET /dashboard-widgets`).
- Produces: edit mode on an `editable` dashboard: add (from the catalogue), remove, move and resize
  by drag or by buttons ("Move left", "Wider", …, each naming the widget), widget settings (KPI for a
  card, `n`/`limit`, and a value per catalogue dimension: a select for region, unit status and
  outcome from the config schema's enums, text for the rest), Save, Cancel.

- [ ] **Step 1: Write the failing tests**: no Edit button on a dashboard with `editable: false`;
  "Move right" then Save sends the layout with x + 1 and `If-Match`; a filter set in settings is
  saved in the widget's config and empty values are left out; a 412 shows "Someone else saved this
  dashboard" with Reload, keeps the edits until Reload is clicked; saving the default as a
  non-Administrator moves the address to the returned copy's id and the next save uses the new ETag;
  a 409 shows the server's title; Cancel restores the saved layout.
- [ ] **Step 2: Run** `npx vitest run src/dashboards`. Expected: FAIL.
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run** again, then `npm test`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): edit, rearrange and save a dashboard`

### Task 7: Copy, delete, reset and share

**Files:**
- Create: `frontend/src/dashboards/ShareDialog.tsx`, `DashboardActions.tsx`, tests
- Modify: `DashboardScreen.tsx`, `frontend/src/frame/Sidebar.tsx` (re-read the list after a change)

**Interfaces:**
- Consumes: Task 1's grantees endpoint; `POST /dashboards/{id}/copy`, `DELETE /dashboards/{id}`,
  `POST /dashboards/{id}/reset`, `GET/POST /dashboards/{id}/shares`, `DELETE …/shares/{share_id}`.
- Produces: Copy (needs `dashboards:create`; asks a name, opens the copy), Delete (own, not the
  default; asks to confirm in the page, not a browser dialog), Reset (only on the user's personal
  copy of the default), Share (owner of an own dashboard with `dashboards:share`): current shares
  with Remove, add a person or a role from the grantees list.

- [ ] **Step 1: Write the failing tests**: an Auditor sees no Copy; a Viewer copies a shared
  dashboard and lands on the copy; Delete asks, then deletes and goes to the default; Reset shows
  only on `kind: "default"` with `owner_id` = me and goes back to the system default; the share
  dialog lists people by name and roles, adds a role share, removes a share, shows a 409 title;
  no Share on the default or a shared dashboard; the sidebar list is re-read after copy, delete and
  reset.
- [ ] **Step 2: Run** `npx vitest run src/dashboards src/frame`. Expected: FAIL.
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run** again, then `npm test`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): copy, delete, reset and share dashboards`

### Task 8: Greek, styles and records

**Files:**
- Modify: `frontend/src/i18n/greek.test.tsx`, `frontend/src/styles.css`, `README.md`, `CHANGELOG.md`,
  `docs/specs/phase-6-slices.md` (slice 3 done, slice 4 in progress, its decisions), `CLAUDE.md`
  (dependency and grantees decision line)

- [ ] **Step 1: Write the failing test**: the Greek guard renders the default dashboard in edit mode
  and fails on English text. Run it. Expected: FAIL until every string is in `el.json`.
- [ ] **Step 2: Fill** the Greek strings; styles for the grid, cards, charts and edit controls
  (light and dark variables). Run `npm test`, `npm run lint`, `npm run typecheck`. Expected: clean.
- [ ] **Step 3: Records** as listed. README: "### A dashboard" with how to edit, share and drill down.
- [ ] **Step 4: Commit** `docs: Phase 6 slice 4 records`

## Calls made in this plan (for the owner)
- Sharing with a person uses a new grantees list (owner's choice, 2026-12-22): names and ids of active
  users and the role names, for anyone with `dashboards:share`; no e-mails.
- Layout changes can be made with buttons as well as by dragging, because react-grid-layout has no
  keyboard support.
- `td_devices` and `matched` cards don't link to Devices: the device grid has no invoice-side filter,
  so the counts would differ. The unexplained matrix links by unit status only (with outcome
  unexplained); its group isn't a grid filter.
- Device-list rows link to Devices with the widget's filters; the device drawer comes in slice 5.
- Delete asks in the page, not in a browser dialog.
