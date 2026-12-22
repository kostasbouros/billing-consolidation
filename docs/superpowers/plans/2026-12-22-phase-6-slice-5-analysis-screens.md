# Phase 6 slice 5: Reconciliation, Customers and Devices screens — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The three analysis screens of a month's run: Reconciliation (six tabs), Customers (roll-up and drawer) and Devices (a virtualised grid of every device and a drawer with both sides and the history), with Esc and j/k.

**Architecture:** Front end only; the backend is not touched. Every call goes through the generated client (`src/api/client.ts`). The new code lives in `src/analysis/` (shared table kit, export button, drawer, key handling), `src/reconciliation/`, `src/customers/` and `src/devices/`. Each screen reads the month's run from the route (`route.run`, set by the period picker), as the dashboard does.

**Tech Stack:** React 19, TypeScript 5.9, Vitest + testing-library (jsdom), react-i18next, and one new library: `@tanstack/react-virtual` 3.15.4 (Task 5, owner's approval asked with this plan).

**Spec:** `docs/specs/phase-6.json` (slice 5 must-haves: Reconciliation, Customers, Devices, frame shortcuts). Slices: `docs/specs/phase-6-slices.md`.

## Global Constraints

- The generated client is the only way to call the API; a file download may be a plain link to the API address (as in slice 3).
- Every visible string comes from `src/i18n/en.json` and `el.json` (same keys; Greek is the default); the Greek guard test covers each new screen.
- No euro fields (ADR 0001). No router library. No server change: sorting of paged tabs is done on screen after loading every page (owner, 2026-12-22).
- A page holds at most 200 rows (`limit` max 200, cursor paging, `next_cursor` null at the end).
- Export: `POST /runs/{id}/exports` `{format, view, region}`; csv needs a view (`devices`, `customers`, `unexplained`, `active-findings`, `overdue`); region `greece` (default), `international`, `all`. Only a user with `exports:create` sees the export control.
- Times shown in Europe/Athens; no IMEI, SIM or name goes to the console.
- Scroll target (verified in slice 6, not here): 18,000 rows, fewer than 100 drawn, no paging controls.

## Review Focus

1. **Filters changed while pages are still arriving:** pages asked for the old filters must not be added to the new list (Devices grid, Customers load-all, paged tabs). Test in Task 4 and Task 1.
2. **A customer key listed twice** (once from AX, once from the invoice side, `customer_from_ax`): the drawer keeps only the devices with the row's `customer_from_ax`, so its count equals the row's (sum of `outcomes`). Test in Task 7.
3. **No run, or a run without results:** each screen says "no published run" (no `route.run`), or "this run has no results" (409), never an empty table that reads as zero. Tests in Tasks 3, 5 and 7.
4. **j/k while typing:** in a text box or select, j and k type; they move rows only when focus is elsewhere. Esc closes the drawer and puts focus back on the row. Test in Task 1 and Task 6.
5. **An export that fails or is left:** a failed export shows the server's error; leaving the screen stops the polling. Test in Task 2.

---

### Task 1: Table kit — load every page, sort, filter, row keys

**Files:**
- Create: `src/analysis/table.ts`, `src/analysis/SortableTable.tsx`, `src/analysis/keys.ts`
- Test: `src/analysis/table.test.ts`, `src/analysis/SortableTable.test.tsx`, `src/analysis/keys.test.tsx`

**Interfaces:**
- Produces:
  - `type Column<T> = { key: string; label: string; value: (row: T) => string | number | null; numeric?: boolean }`
  - `sortRows<T>(rows: T[], col: Column<T>, dir: "asc" | "desc"): T[]` — numbers numerically, text with `Intl.Collator("el")`, nulls last in both directions; stable.
  - `filterRows<T>(rows: T[], cols: Column<T>[], text: string): T[]` — case- and accent-insensitive "contains" over the columns' values; empty text keeps all.
  - `loadAll<T>(page: (cursor: string | undefined) => Promise<{ items: T[]; next_cursor: string | null } | Failure>, signal: AbortSignal): Promise<T[] | Failure>` with `type Failure = { failed: true; status: number }`.
  - `useLoadAll<T>(key: string | null, page): { rows: T[] | null; status: "loading" | "ready" | "noRun" | "noResults" | "error" }` — key `null` → `noRun`; 409 → `noResults`; a changed key aborts the old load and drops its answer.
  - `<SortableTable<T> columns rows rowKey caption selected onSelect onOpen />` — header buttons with `aria-sort`; a click on the current header flips the order; `selected` row gets `aria-selected`.
  - `useRowKeys(count: number, selected: number, setSelected: (i: number) => void, onOpen: (i: number) => void): void` — j next, k previous (clamped), Enter opens; ignored while focus is in `input`, `select`, `textarea` or `[contenteditable]`, or with Ctrl/Alt/Meta.

- [ ] **Step 1: Write the failing tests**
  - `sortRows`: `[{n:10},{n:2},{n:null}]` asc → 2, 10, null; desc → 10, 2, null. Text `["Ωμέγα","άλφα","Beta"]` asc → `άλφα, Beta, Ωμέγα` per the el collator.
  - `filterRows`: "αλφα" finds "Άλφα ΑΕ"; "" keeps all.
  - `loadAll`: three pages (cursors undefined → "a" → "b", last `next_cursor: null`) give all items in order; a page answering 500 gives `{failed:true,status:500}`; an aborted signal stops before the next page.
  - `useLoadAll`: key changed from "1" to "2" while "1"'s second page is pending → rows are only key "2"'s; key `null` → `noRun`; 409 → `noResults`.
  - `SortableTable`: clicking "Devices" sorts ascending and sets `aria-sort="ascending"`, clicking again → descending.
  - `useRowKeys`: j, j, k → selected 1; j inside a focused `<input>` leaves selection at 0; Enter calls onOpen(selected).
- [ ] **Step 2: Run** `npx vitest run src/analysis` — Expected: FAIL, modules missing.
- [ ] **Step 3: Implement** the files above.
- [ ] **Step 4: Run** `npx vitest run src/analysis` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): table kit for the analysis screens: load every page, sort, filter, j/k`

### Task 2: Export control

**Files:**
- Create: `src/analysis/ExportButton.tsx`
- Test: `src/analysis/ExportButton.test.tsx`

**Interfaces:**
- Consumes: `me.permissions`.
- Produces: `<ExportButton me runId format view pollMs? />` where `format: "xlsx" | "csv"`, `view: ExportView | null`, `pollMs` default 2000.

Behaviour: hidden without `exports:create`. A region select (Greece default, International, All) and an Export button. On click: POST with a new `Idempotency-Key`, then GET `/exports/{id}` every `pollMs` until `succeeded` (show a download link to `/api/v1/exports/{id}/download` with the file name and row count) or `failed` (show `error`). Polling stops on unmount.

- [ ] **Step 1: Write the failing tests:** hidden for a Viewer (no `exports:create`); POST body is `{format:"csv",view:"overdue",region:"international"}` after choosing International; queued → succeeded shows a link whose href ends `/exports/5/download`; failed shows the error text; unmount before the second poll → no further GET (fake timers).
- [ ] **Step 2: Run** `npx vitest run src/analysis/ExportButton.test.tsx` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the same — Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): export a run's view and download it when ready`

### Task 3: Reconciliation screen, six tabs

**Files:**
- Create: `src/reconciliation/ReconciliationScreen.tsx`, `src/reconciliation/tabs.tsx`
- Modify: `src/frame/Frame.tsx` (render it for `reconciliation`)
- Test: `src/reconciliation/ReconciliationScreen.test.tsx`

**Interfaces:**
- Consumes: Task 1 (`useLoadAll`, `SortableTable`, `filterRows`), Task 2 (`ExportButton`), `useRoute`.
- Produces: tab ids in the address as `#/reconciliation/<tab>`: `products`, `services`, `unexplained`, `active-units`, `overdue`, `swaps` (default `products`).

| Tab | Source | Server filter | Export |
|---|---|---|---|
| Products | `GET /runs/{id}/products` (whole) | — | xlsx, view null |
| Services | `/services` (whole) | — | xlsx, view null |
| Unexplained | `/unexplained` (whole) | — | csv `unexplained` |
| Active-units check | `/active-findings` (all pages) | `finding` select | csv `active-findings` |
| Overdue billing | `/overdue` (all pages) | `kind` select | csv `overdue` |
| Probable swaps | `/devices?probable_swap=true` (all pages) | — | xlsx, view null (the export takes no filters, so a csv of `devices` would hold every device) |

Each tab: sortable columns, a text filter, and the export control. Products and Services show one count column per outcome, in `OUTCOMES` order from slice 4.

- [ ] **Step 1: Write the failing tests:** for each of the six tabs, one test each for loading ("Loading…"), empty ("No rows"), error (500 → "Could not load") and data (a row's value shown); the finding select sends `finding=routes`; no `route.run` → "no published run"; 409 → "this run has no results"; export hidden for a Viewer.
- [ ] **Step 2: Run** `npx vitest run src/reconciliation` — Expected: FAIL.
- [ ] **Step 3: Implement**, and wire the screen in `Frame.tsx`.
- [ ] **Step 4: Run** `npm test` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): reconciliation screen with six sortable, filterable, exportable tabs`

### Task 4: Device pages as you scroll

**Files:**
- Create: `src/devices/pages.ts`
- Test: `src/devices/pages.test.tsx`

**Interfaces:**
- Produces: `useDevicePages(runId: number | undefined, filters: Record<string, string>): { rows: Device[]; done: boolean; status: "loading" | "ready" | "noRun" | "noResults" | "error"; more: () => void }` — `more()` asks for the next page (limit 200) unless one is pending or `done`; a filter change restarts from the first page and drops answers for the old filters. `type Device = components["schemas"]["DeviceOut"]`.

- [ ] **Step 1: Write the failing tests:** every DIMENSIONS filter in the route reaches the query (`customer, company, product, service, region, business_line, unit_status, outcome`); `more()` sends `cursor=<next_cursor>`; two `more()` calls while one is pending send one request; filters changed while page 2 of the old filters is pending → rows hold only the new filters' page; 409 → `noResults`.
- [ ] **Step 2: Run** `npx vitest run src/devices/pages.test.tsx` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the same — Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): load a run's devices page by page`

### Task 5: Devices grid, virtualised

**Files:**
- Create: `src/devices/DevicesScreen.tsx`, `src/devices/DeviceGrid.tsx`, `src/devices/FilterBar.tsx`
- Modify: `package.json`, `package-lock.json` (`@tanstack/react-virtual@3.15.4`), `src/frame/Frame.tsx`
- Test: `src/devices/DevicesScreen.test.tsx`

**Interfaces:**
- Consumes: Task 4, Task 1 (`useRowKeys`), `useRoute` (filters live in the address, so slice 4's drill links land filtered).
- Produces: `<DeviceGrid rows selected onSelect onOpen onNearEnd estimate? />` drawn with `useVirtualizer` (row height 36, overscan 10); `onNearEnd` fires when the last drawn row is within 20 of the loaded end.

The filter bar has a select per dimension (outcome, unit status, region, business line) and a text box per free-text dimension (customer, company, product, service); applying writes them to the route. The grid shows a count of loaded rows and "more loading" until `done`.

- [ ] **Step 1: Write the failing tests:** with 1,000 loaded rows fewer than 100 `role="row"` elements are drawn (pass the virtualizer an `initialRect` of 1000×600 in tests); choosing outcome "unexplained" puts `outcome=unexplained` in the address and the request; scrolling near the end calls `more()` (fire a scroll on the scroller); j then Enter opens the drawer of row 2; no run → "no published run".
- [ ] **Step 2: Run** `npx vitest run src/devices` — Expected: FAIL.
- [ ] **Step 3: Install** `npm install @tanstack/react-virtual@3.15.4` and check the lockfile adds only it and `@tanstack/virtual-core`.
- [ ] **Step 4: Implement**, and wire the screen in `Frame.tsx`.
- [ ] **Step 5: Run** `npm test` — Expected: PASS.
- [ ] **Step 6: Commit** `feat(web): devices grid virtualised with TanStack Virtual, filtered from the address`

### Task 6: Drawer and the device drawer

**Files:**
- Create: `src/analysis/Drawer.tsx`, `src/devices/DeviceDrawer.tsx`
- Modify: `src/devices/DevicesScreen.tsx`
- Test: `src/analysis/Drawer.test.tsx`, `src/devices/DeviceDrawer.test.tsx`

**Interfaces:**
- Produces: `<Drawer title onClose>{children}</Drawer>` — a `role="dialog"` side panel in the page (not a browser pop-up), heading and Close button, Esc closes, focus moves to it on open and back to the opener on close. `<DeviceDrawer device onClose />`.

The device drawer shows two columns side by side: 3DT (on invoice, region, company, unit name, services, invoice number) and AX (on AX, billing customer code and name, vehicle, entities, products), then the unit-listing fields (unit status, last data days, product info, model, created date), the review reason, and the history table from `GET /devices/{key}/history` (period, outcome, customer, unit status), newest first. SIM is not shown in the drawer heading and is never logged.

- [ ] **Step 1: Write the failing tests:** Esc closes and focus returns to the opener; a text box inside the drawer still receives Esc-less typing of "j"; the drawer shows a 3DT value and an AX value in their own columns; the history request is `/devices/<key>/history` and its rows are listed newest first; a history error shows "Could not load".
- [ ] **Step 2: Run** `npx vitest run src/analysis/Drawer.test.tsx src/devices/DeviceDrawer.test.tsx` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `npm test` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): device drawer with both sides and the history; Esc closes drawers`

### Task 7: Customers screen and drawer

**Files:**
- Create: `src/customers/CustomersScreen.tsx`, `src/customers/CustomerDrawer.tsx`
- Modify: `src/frame/Frame.tsx`
- Test: `src/customers/CustomersScreen.test.tsx`

**Interfaces:**
- Consumes: Task 1, Task 2 (csv view `customers`), Task 6 (`Drawer`).

The grid loads every page of `/runs/{id}/customers` (with `flag` from the flag select), sorts and filters on screen, and has columns customer, from AX, 3DT devices, AX devices, gap, flag, then one per outcome. Opening a row shows its figures and its devices: every page of `/devices?customer=<key>`, kept only where `customer_from_ax` equals the row's; the drawer heading says how many. A device row opens Devices filtered to that customer.

- [ ] **Step 1: Write the failing tests:** the flag select sends `flag=ax_bills_more`; a customer whose key appears twice (from AX and not) → each drawer lists only its own devices and its count equals the sum of the row's `outcomes`; loading, empty, error, no run and 409 states; export hidden for a Viewer.
- [ ] **Step 2: Run** `npx vitest run src/customers` — Expected: FAIL.
- [ ] **Step 3: Implement**, and wire it in `Frame.tsx`.
- [ ] **Step 4: Run** `npm test` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): customers roll-up with flag filter and a drawer of the customer's devices`

### Task 8: Greek, styles and records

**Files:**
- Modify: `src/i18n/el.json`, `src/i18n/en.json`, `src/i18n/greek.test.tsx`, `src/styles.css`, `CHANGELOG.md`, `README.md`, `CLAUDE.md`, `docs/specs/phase-6-slices.md`

- [ ] **Step 1:** Add the three screens to the Greek guard test; run it — Expected: PASS only once every new key has Greek text. Break one Greek string on purpose and watch it fail, then restore it.
- [ ] **Step 2:** Styles: tabs, the drawer (side panel; full width under 700 px), the virtual grid, the selected row; check any new colour pair in `contrast.test.ts`.
- [ ] **Step 3:** Records: CHANGELOG (Added), README (the three screens and the keys), CLAUDE.md decision line for `@tanstack/react-virtual` and the sorting ruling, slices file (slice 4 done, slice 5 decisions).
- [ ] **Step 4: Run** `npm run lint && npm run typecheck && npm test` — Expected: all clean.
- [ ] **Step 5: Commit** `docs: Phase 6 slice 5 records, Greek check and analysis styles`

## Closing checks

- `npm run lint`, `npm run typecheck`, `npm test` — Expected: clean, all pass.
- `cd ../backend && uv run pytest -q tests/unit` — Expected: pass (backend untouched).
- `git diff --stat main..HEAD -- backend` — Expected: empty.
