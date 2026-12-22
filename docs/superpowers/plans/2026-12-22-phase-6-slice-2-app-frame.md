# Phase 6 slice 2: translation layer and app frame — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every UI string in Greek and English through i18next; dates, times and numbers in the plan's formats; the plan 7.1 app frame (sidebar by permission, period picker, user menu with language and theme, dark mode); the URL hash keeps screen, period and filters.

**Architecture:** `src/i18n/` holds the i18next setup, `el.json` and `en.json`, and the format helpers (`Intl`, no date library). `src/frame/` holds the sidebar, top bar, period picker and user menu; `src/route.ts` parses and builds the hash (`#/<screen>?period=…&run=…&<filters>`). Screens that arrive in later slices show a placeholder page with their title. The front end calls the API only through the generated client.

**Tech stack:** React 19, TypeScript 5.9, Vite, Vitest with testing-library and jsdom; new: `i18next` 27 and `react-i18next` 18 (owner-approved in the Phase 6 spec; checked 2026-12-22: i18next project on GitHub, MIT, published since 2012 and 2015, about 41 and 31 million weekly downloads).

**Spec:** `docs/specs/phase-6.json` (slice 2; must-haves "Greek and English" and "App frame").

Commands run in `frontend/`: `npm run lint`, `npm run typecheck`, `npm test`.

## Global constraints

- Only `i18next` and `react-i18next` are added, pinned in `package-lock.json`; the lockfile diff holds them and `html-parse-stringify` only.
- Every UI string comes from the resource files; a test fails if a key exists in one language and not the other.
- Dates `dd/MM/yyyy`, times in `Europe/Athens`, numbers `el-GR`, through `Intl`.
- Status colours always come with a text label; WCAG 2.1 AA contrast (4.5:1 for text) in light and dark.
- No router library: the URL hash stays.
- Cases and Rules & mappings are not shown (Phase 7).
- Test-first, one test at a time.

## Calls made in this plan (the owner may correct them)

- **Default language Greek**, when the browser has no stored choice; the switch is in the user menu and remembered in `localStorage` (`portal.lang`). Tests render in English unless they test Greek.
- **The audit log keeps UTC times**, as decided on 2026-12-22 for Phase 5; only its labels are translated. Every other time is shown in Europe/Athens.
- **Keyboard shortcuts (`Esc`, `j`, `k`) move to slice 5**, where the first drawers and grids arrive; slice 2 has nothing for them to act on.
- **Theme:** system, light or dark, in the user menu, remembered in `localStorage` (`portal.theme`); "system" follows `prefers-color-scheme`.
- **Picking a run:** the picker lists months that have a run the user can read. For each month it uses the published run; a user with `runs:create` also gets the newest finished run of a month with none published, marked "not published". The default is the latest month with a published run, else (with `runs:create`) the latest finished run.

## Review focus

1. A user with no readable runs (a new install, or a Viewer before the first publish): the picker says so and the frame still works. Task 4 test.
2. A hash with an unknown screen, a malformed period or an unknown filter: the frame shows "page not found" or ignores the bad part, and never crashes. Task 3 test.
3. A stored language or theme value that is not one of the known ones: fall back to the default. Task 1 and Task 5 tests.
4. A Greek string much longer than the English one in the 252 px sidebar: it wraps, never overflows. A CSS rule (`overflow-wrap: anywhere`) and a Task 5 check that sidebar labels sit in a wrapping element.
5. Signing out and in as another user in the same tab must not keep the previous user's period or sidebar state that they can't see. Task 4 test: the run id in the hash is re-checked against the new user's list.

---

### Task 1: i18n setup, resource files, key parity, format helpers

**Files:**
- Modify: `package.json`, `package-lock.json` (`npm install i18next@^27.2 react-i18next@^18.0`)
- Create: `src/i18n/index.ts`, `src/i18n/el.json`, `src/i18n/en.json`, `src/i18n/format.ts`
- Modify: `src/main.tsx` (import `./i18n` before rendering)
- Test: `src/i18n/i18n.test.ts`, `src/i18n/format.test.ts`

**Interfaces:**
- Produces:
  - `LANGUAGES = ["el", "en"] as const`, `type Language`
  - `initI18n(lang?: Language): i18n` — sets up i18next with both resources, `fallbackLng: "en"`, `interpolation.escapeValue: false` (React escapes); lang from the argument, else `localStorage["portal.lang"]` if valid, else `"el"`.
  - `setLanguage(lang: Language): void` — changes language and stores it.
  - `formatDate(d: Date | string): string` → `dd/MM/yyyy` in Europe/Athens; `formatDateTime(d): string` → `dd/MM/yyyy HH:mm` in Europe/Athens; `formatUtc(d): string` → `dd/MM/yyyy HH:mm UTC` (audit log); `formatNumber(n: number, digits?: number): string` → `el-GR`; `formatPeriod("2026-11", lang): string` → "Νοέμβριος 2026" / "November 2026".
- [ ] **Step 1: failing tests**, one at a time:
  - `every key exists in both languages` (flatten both JSON files; same key set; no empty value).
  - `an unknown stored language falls back to Greek` (`localStorage["portal.lang"] = "fr"` → `initI18n().language === "el"`).
  - `setLanguage stores the choice`.
  - format: `formatDate("2026-11-30T23:30:00Z") === "01/12/2026"` (Athens is UTC+2 in winter); `formatDateTime("2026-07-01T10:05:00Z") === "01/07/2026 13:05"` (summer, UTC+3); `formatUtc("2026-12-22T09:47:34Z") === "22/12/2026 09:47 UTC"`; `formatNumber(17776) === "17.776"`; `formatNumber(62.13, 2) === "62,13"`; `formatPeriod("2026-11", "el") === "Νοέμβριος 2026"`, `"en"` → `"November 2026"`. Expected values written by hand.
- [ ] **Step 2:** install the two packages, implement, run each test — PASS. Check `git diff package-lock.json` adds only `i18next`, `react-i18next`, `html-parse-stringify`.
- [ ] **Step 3: Commit** `feat(web): Greek and English strings and formats` (with the decision line for the dependency in `CLAUDE.md` in this commit).

### Task 2: Move every existing string into the resource files

**Files:**
- Modify: `src/App.tsx`, `src/auth/*.tsx`, `src/auth/messages.ts`, `src/admin/*.tsx`, `src/i18n/el.json`, `src/i18n/en.json`, existing tests only where they set up i18n (a shared `src/testing/i18n.ts` that calls `initI18n("en")` in `beforeEach`; added to `vitest` `setupFiles`)
- Test: existing screen tests (unchanged English expectations), plus `src/i18n/greek.test.tsx`

**Interfaces:**
- Consumes: Task 1's `initI18n`, `useTranslation` from react-i18next.
- Produces: key namespaces `common.*`, `auth.*`, `admin.*`, `frame.*`. Times in the audit log go through `formatUtc`; any other date shown through `formatDate`/`formatDateTime`.
- [ ] **Step 1: failing test** `the sign-in screen in Greek shows Greek labels` (render `App` after `initI18n("el")`; `findByRole("heading", { name: "Σύνδεση" })`, labels "Email" → "Email" stays, "Κωδικός πρόσβασης").
- [ ] **Step 2:** move strings screen by screen; after each screen run `npm test` — the existing English tests must still pass unchanged (they prove nothing was lost). The one exception: a test that asserts a date format changes only if the date now goes through a format helper, with the hand-written expected value.
- [ ] **Step 3: failing test, then pass:** `no hard-coded text is left in a screen` — a test that renders each admin and auth screen in Greek with the fake API and fails if any of these English words appears: "Sign in", "Password", "Users", "Roles", "Settings", "Audit log", "Save", "Cancel", "Loading". (A guard, not a proof; review covers the rest.)
- [ ] **Step 4: Commit** `refactor(web): every screen string from the resource files` — behaviour in English is unchanged, and the tests that prove it are unchanged.

### Task 3: Hash route: screen, period, run and filters

**Files:**
- Create: `src/route.ts`
- Modify: `src/useHash.ts` (keep; `useRoute()` wraps it)
- Test: `src/route.test.ts`

**Interfaces:**
- Produces:
  - `SCREENS = ["dashboards", "reconciliation", "customers", "devices", "trends", "imports", "admin"] as const`, `type Screen`
  - `type Route = { screen: Screen | "unknown"; rest: string; period?: string; run?: number; filters: Record<string, string> }`
  - `parseRoute(hash: string): Route` — `""` → `dashboards`; `/admin/users` → `admin`, rest `/users`; query `period` kept only if it matches `^\d{4}-(0[1-9]|1[0-2])$`; `run` only if a positive integer; `filters` keeps only the eight catalogue dimensions (`customer company product service region business_line unit_status outcome`), others dropped.
  - `buildRoute(r: Partial<Route> & { screen: Screen }): string` — the hash without `#`, query keys in a fixed order, empty values left out.
  - `useRoute(): [Route, (next: Partial<Route>) => void]` — the setter keeps the parts not given (navigate by changing `window.location.hash`).
- [ ] **Step 1: failing tests**, one at a time: round trip `buildRoute(parseRoute(h)) === h` for `"/devices?period=2026-11&run=12&customer=542655552&outcome=unexplained"`; `"/nowhere"` → `unknown`; `period=2026-13` dropped; `run=-1` and `run=abc` dropped; `plate=X` dropped; `""` → dashboards; `/admin/users` → admin with rest `/users`.
- [ ] **Step 2:** implement; PASS.
- [ ] **Step 3: Commit** `feat(web): screen, period and filters in the URL hash`.

### Task 4: Period picker

**Files:**
- Create: `src/frame/PeriodPicker.tsx`, `src/frame/runs.ts`
- Test: `src/frame/PeriodPicker.test.tsx`, `src/frame/runs.test.ts`

**Interfaces:**
- Consumes: `GET /api/v1/runs?limit=200` (newest first, `RunOut`), `useRoute`, `formatPeriod`.
- Produces:
  - `type PeriodChoice = { period: string; runId: number; published: boolean }`
  - `choices(runs: RunOut[], canSeeUnpublished: boolean): PeriodChoice[]` — one per month, newest month first: the published run, else (if `canSeeUnpublished`) the newest run with status `succeeded`; months with neither are left out.
  - `defaultChoice(c: PeriodChoice[]): PeriodChoice | undefined` — the newest published, else the newest.
  - `<PeriodPicker me={Me} />` — a labelled `<select>` ("Period" / "Περίοδος"); "not published" marked in text; changing it sets `period` and `run` in the route; when the route has no or an unknown run, it sets the default with `replace` semantics (no extra history entry).
- [ ] **Step 1: failing tests** (`runs.test.ts`, hand-built `RunOut` lists): published wins over a newer succeeded run of the same month; a failed or queued run is never a choice; without `canSeeUnpublished` a month with no published run is left out; default is the newest published even when a newer unpublished month exists.
- [ ] **Step 2: failing tests** (`PeriodPicker.test.tsx`, fake API): shows "November 2026" selected by default and puts `period=2026-11&run=<id>` in the hash; picking another month changes the hash; with no runs it shows "No published results yet" and no select; a hash naming a run that is not in the user's list is replaced by the default (Review focus 5); a 403 or network error shows a short error, the frame still renders.
- [ ] **Step 3:** implement; PASS.
- [ ] **Step 4: Commit** `feat(web): period picker`.

### Task 5: Frame: sidebar by permission, user menu, language and theme, placeholders

**Files:**
- Create: `src/frame/Frame.tsx`, `src/frame/Sidebar.tsx`, `src/frame/UserMenu.tsx`, `src/frame/theme.ts`, `src/frame/Placeholder.tsx`
- Modify: `src/App.tsx` (the `Shell` becomes `Frame`), `src/styles.css` (`[data-theme]` variables, collapsible sidebar, wrapping labels), `src/i18n/*.json`
- Test: `src/frame/Sidebar.test.tsx`, `src/frame/UserMenu.test.tsx`, `src/frame/theme.test.ts`, `src/frame/contrast.test.ts`, `src/App.test.tsx` (existing tests keep passing)

**Interfaces:**
- Consumes: `useRoute`, `PeriodPicker`, `GET /api/v1/dashboards` (list, `kind`), `setLanguage`, `canAdminister`.
- Produces:
  - Sidebar entries and their permission: Dashboards `dashboards:read` (under it the user's dashboards grouped Own / Shared with me / Default, from the list); Reconciliation, Customers, Devices, Trends `runs:read`; divider; Imports `imports:read`; Administration via `canAdminister`. The current screen has `aria-current="page"`. Collapse button (`aria-expanded`), width 252 px open, icons-free narrow rail closed; state in `localStorage["portal.sidebar"]`.
  - `type Theme = "system" | "light" | "dark"`; `applyTheme(t: Theme): void` sets `document.documentElement.dataset.theme` (removed for system) and stores it; an unknown stored value is "system".
  - User menu: display name and email, language select (Ελληνικά / English), theme select, sign out.
  - `<Placeholder screen>` — the screen's title and "Arrives in a later slice" / Greek; `unknown` screen → "Page not found".
  - CSS: the light variables on `:root`, dark ones on `[data-theme="dark"]` and on `@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) }`; sidebar labels `overflow-wrap: anywhere`.
- [ ] **Step 1: failing tests**, one at a time:
  - Sidebar per role (hand-written table; `Me` permissions copied from the seed's role lists): Administrator → Dashboards, Reconciliation, Customers, Devices, Trends, Imports, Administration; Billing manager → the same with Administration (it holds `roles:read` and `settings:read`); Analyst → all but Administration; Viewer → Dashboards, Reconciliation, Customers, Devices, Trends; Auditor → all seven (it holds `audit:read`). No role sees Cases or Rules & mappings.
  - The dashboards list groups own, shared and default, and each links to `#/dashboards/<id>` keeping the period.
  - A reload of `#/devices?period=2026-11&run=12&outcome=unexplained` renders the Devices placeholder with that period selected and the filter still in the hash.
  - `#/nowhere` shows "Page not found".
  - Language switch re-renders in Greek and stores `portal.lang`; theme switch sets `data-theme` and stores `portal.theme`; unknown stored theme → system.
  - Collapse toggles `aria-expanded` and is remembered.
  - `contrast.test.ts`: reads `styles.css`, takes `--text`/`--bg`, `--text`/`--surface`, `--muted`/`--surface`, `--accent`/`--surface`, `#fff`/`--accent` (button), `--ok`/`--surface`, `--bad`/`--surface` in both themes, and asserts a WCAG contrast ratio ≥ 4.5 for each (the ratio formula from WCAG 2.1, written in the test).
- [ ] **Step 2:** implement until each passes; the existing `App.test.tsx` tests still pass (update only selectors that named the old Phase 0 placeholder text, which this task replaces).
- [ ] **Step 3: Commit** `feat(web): app frame with sidebar, user menu, language and theme`.

### Task 6: Records

**Files:** `CHANGELOG.md`, `README.md` (language switch and theme: where they are and what is remembered), `docs/specs/phase-6-slices.md` (slice 1 done with PR #26, slice 2 in progress and its decisions), `CLAUDE.md` decision line if not already added in Task 1.
- [ ] **Step 1:** `npm run lint`, `npm run typecheck`, `npm test` — all green; backend untouched (no schema change, so no client regeneration).
- [ ] **Step 2: Commit** `docs: Phase 6 slice 2 records`.
