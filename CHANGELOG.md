# Changelog

## Unreleased

### Fixed

- One dashboard widget that fails or takes too long no longer takes the whole dashboard down. It says "This widget could not load." with a Retry button for that widget only; the others show their numbers. In the API, `POST /runs/{id}/widget-data` answers `"status": "error"` for it, with `error` as `timeout`, `query_failed` or `time_budget` (no widget is started after 20 seconds of one request).
- A month can have several files of each kind, for example one 3DT invoice per reseller (ADR 0011). A newer file updates the rows it shares with an earlier one and adds the others. Before, the review offered only "Confirm and replace" once one file was confirmed, so a run saw just one invoice. "Confirm and replace" is gone from the screen; to take a file out, remove it. Runs have `unit_batch_ids` (migration 0018: run `alembic upgrade head`). **Months published with only one of their invoices are incomplete: confirm the others, run again and publish.**
- An invoice's review compares it with last month's invoice of the same reseller (one they share a company with), not with all of them.
- The default dashboard no longer cuts off its widgets. Migration 0013 makes them taller where the default was never edited; run `alembic upgrade head`.
- Leaving the Rules page with unsaved changes asks first, and Publish asks before it publishes, naming the run it replaces.
- Table rows can be reached with Tab; column names, the month picker and the menu stay in view; wide tables scroll in their own box, and the menu and dashboard fit a narrow screen.
- Typed device filters match any part of a name, ignoring case and accents. Values from a link stay exact.
- A confirmed file no longer says "Ready for review" in the upload list, and rows without a product or service say so.
- Esc closes the account menu and returns the focus to the user's name.
- In dashboard edit mode each widget's toolbar starts with the widget's name, so the name stays visible when the buttons wrap on small widgets such as KPI cards.
- The daily retention job also deletes finished folder-import and retention jobs older than 30 days; the folder import adds one every 5 minutes.
- An `.xlsx` that unpacks to more than 1 GB is refused before it is read (upload_max_mb only limits the packed size).
- Folder import logs a refused file without its name, which may hold a customer's name.
- An AI summary written before a month was republished is marked out of date on the panel, which asks for a new one.
- Folder import skips `Thumbs.db`, `desktop.ini`, Excel lock files and hidden names (they went to `failed/`), and a file held open by another program waits for the next look instead of stopping the scan.

### Changed

- "Matched" means the same everywhere on screen: matched by ID or by vehicle, on the 3DT invoice (owner's decision of 2026-12-24). The 12-month trend and the Trends table counted matches by ID only, so their figures rise to agree with the dashboard card. A month from the old history file that has no vehicle figure shows a gap. The AI summary is sent the same figure as `matched`, with the ID-only one as `matched_by_id`; summaries already written do not change. The stored columns, `GET /trends` and the Power BI view `period_kpi` do not change: there `matched` is by ID and `name_matched` by vehicle, so add the two.
- An import needs only the columns that affect results (README, "Files with other headings"). A missing optional column loads as blank with the warning `column_missing`; before, the file was refused.
- A unit listing's title may give its date as `01 Oct 2026 01:17` as well as `01/10/2026 01:17`. If "Last Data Elapsed" is blank, the days are worked out from the report date and "Last data received".
- An invoice sheet not named like "November 2026" takes the month chosen at upload.
- A file with unknown headings has the new status `needs_mapping` ("Needs columns") instead of `failed`.
- `npm run e2e` also runs the browser test for matching and removing.
- Customers opens with the largest gap first; zeros are muted; dates and months are written out.
- Each outcome has its own colour, and the trend chart shows its scale and months.
- The interface uses self-hosted Inter (it has Greek letters) and IBM Plex Mono.
- "API ready" is no longer shown; the bar only says when the API is not ready.
- Tests use httpx2 instead of httpx (dev dependency swapped), because Starlette's TestClient switches to httpx2 once anthropic brings it in.
- Links take the accent colour; in dark mode they had the browser's default blue, which failed contrast.
- Each dashboard widget can be reached with Tab, so one that overflows can be scrolled from the keyboard.
- A set-password link's expiry is shown in Athens time (it used the browser's own format and zone).
- Dark mode buttons use dark text on the light accent, so they meet WCAG AA contrast.
- **Breaking:** `SESSION_TTL_MINUTES` is gone; the session length is the `session_ttl_minutes` setting (default 480), changed with `PATCH /settings/session_ttl_minutes`. The lockout limits are settings too.
- **Breaking:** migration 0009 adds the database role `portal_app`, which may only add and read audit rows. The app connects as the role in `DATABASE_ROLE` (`portal_app` in Docker); migrations still run as the owner. Run `alembic upgrade head` before starting the new version.
- An Administrator must set up an authenticator app at the next sign-in, and every deployment needs `TOTP_ENCRYPTION_KEY` (README, "Sign-in and administration").
- Vehicle keys write every Greek letter as Latin and drop accents (`ΓΔΛ 12` → `GDL12`, `Ό` → `O`), so plates typed in Greek or Latin match.

### Added

- Devices opens more of the numbers on a dashboard. New filters: **With no value for** (company, product, service, region or business line) and **Unexplained: company** (in AX or not). Each count in the Unexplained devices table is now a link, and so are "3DT invoiced devices", "Matched" and the vehicle-match part of the bar, which open the devices on the 3DT invoice only. In the API, `GET /runs/{id}/devices` takes `list=invoiced`, `list=matched`, `blank=` (may repeat) and `unexplained_group=`; asking for a blank and a value of the same thing is a 422. The list download takes the same filters. No migration.
- "Confirm all" on Imports confirms every file that is ready for review. The month also says how many files still wait, because a run uses only confirmed files.
- Remove an imported file, or delete a whole month, on Imports (Administrator and Billing manager). The portal first says what will go: the runs that used the file, their results and exports, and the month's trend figures. Review cases, notes and marks stay, and a case shows "Waiting for new data" until the month is published again. It can't be undone, and a locked month refuses. API: `GET .../removal` and `DELETE` on `/imports/{id}` and `/periods/{period}`; permissions `imports:delete` and `periods:delete` (ADR 0009). Run `alembic upgrade head` (migration 0017) and then the seed; Docker Compose does both.
- Match columns: a file whose headings the portal does not know shows "Needs columns", and anyone who may upload can say which column holds what. The match is remembered for later files with the same headings, and "Change columns" on the review page corrects it. API: `GET` and `POST /imports/{id}/columns`; an import's `column_match` says whose match was used (ADR 0010, migration 0017).
- A list of customer invoices is recognised and refused with the reason: it has no device column, so export the AX agreements instead.
- Customers show the customer's name, not just its ID: an AX customer's billing name from the AX agreements file (`Πελάτης Τιμολόγησης`), with the billing code in a new **AX code** column; any other customer's 3DT company. The drawer is titled with the name and code, and the Customer column of the device lists (Devices, the customer drawer) shows the name too, also for a device with no AX line of its own. The API's customer and device rows get `customer_name`, and the customers CSV and the "customers with a gap" list download get a `customer_name` column after `customer_from_ax`. No migration.
- Cases show what the case is about. The list gets **Company** and **Unit name** columns. A device case's drawer shows the device as the files described it in the case's newest month (3DT invoice, AX and unit listing) and a **Where to fix it** line from its unexplained group and unit status; a customer case is titled with the customer's name. The API's cases get `subject_name` and `unit_name`, and a case's detail gets `seen_in_period` and `device`. No migration.
- `backend/tests/fixtures/source_headers_2026-11.json`: the layout of the three November source files (sheets, header rows, each column's header, letter, value types and role), headers only, no data. Reference only.
- Devices: tick many devices, or all that the filters find, and set a product, a status or both by hand, with Undo. A label only: no figure changes. A status also resolves the devices' open cases. The devices CSV and the KPI lists get two columns, `marked_product` and `marked_status`. Migration 0016; run `alembic upgrade head`.
- A ready-made dashboard, Connections: 3DT devices, AX connections (unique job numbers) and subscriptions (agreement lines) by product, and B2B and B2C connections per month with opening, new, disconnected, closing and churn. An earlier month counts as soon as its agreements file is confirmed; it needs no run. Run the seed (`python -m app.db.seed`) to add the dashboard; Docker Compose does it. No migration.
- The language can be chosen on the sign-in, two-step, authenticator set-up and set-password screens, as well as in the account menu: Greek, English and any language an Administrator added. The choice is remembered in the browser.
- Eight KPIs for sales, support, implementation and management, on four ready-made dashboards everyone can open and copy: match %, new and resolved unexplained, unexplained for 2+ months, unexplained and silent, overdue AX lines, customers with a gap, open and overdue cases, probable swaps. Each card opens the list it counts.
- Copy and Excel download on those lists, and a role for it: Operations, a Viewer who may download them. Run `alembic upgrade head` (migration 0014) and then the seed, which adds the role and the dashboards; Docker Compose does both.

- A manual in `docs/manual/` (draft 8): installation, features, user guide and administration, with screenshots taken on the anonymised test data. Its planning notes and verification report are in `docs/manual/_plan/`.
- The production web server sends a Content-Security-Policy (`default-src 'self'`, no framing).
- Phase 8 retention: a daily worker job deletes the months older than `retention_months` (a new setting, default 24): their runs, import batches with their lines, stored originals and exports, and closed cases last changed before that month. Each month's KPIs stay for the trend chart. Each purge is audited as `retention.purge`, with counts only.
- Phase 8 operations: `deploy/compose.prod.yml` (nginx serving the built front end on 443 with `/api` proxied, WAL archiving, no other published port), `deploy/backup.sh` (nightly pg_dump, roles, uploads; weekly base backup), `deploy/restore_drill.sh` (restores into a throwaway Postgres and compares `python -m app.run_totals`, logging the result), a twelve-month load test (`pytest -m load`), `docs/deployment.md` and `docs/user-guide.md`.
- Phase 10 Power BI: migration 0012 adds the `reporting` schema, read-only views over published months, and the role `portal_reporting`, which can read only those views. `deploy/compose.reporting.yml` opens the Postgres port to the BI gateway.
- Phase 10 folder import: with `IMPORT_WATCH_DIR` set, the worker imports `<dir>/<YYYY-MM>/` files every 5 minutes through the upload checks, moving them to `processed/` or to `failed/` with the reason.
- Phase 10 AI summary (ADR 0007): `GET` and `POST /periods/{period}/summary`, and a panel on Reconciliation that also says why the last attempt failed. Only counts are sent to the provider, and readers can see them. On in the Docker stack with Claude (`claude-opus-5-5`); it needs `ANTHROPIC_API_KEY`. Adds anthropic 1.17.0 (Anthropic's official SDK), which brings httpx2, httpcore2, jiter, docstring-parser, sniffio and truststore.

- Phase 7 review cases: publishing a month opens a case for each unexplained device or adds the month to its open case (migration 0011, `core.review_case_period`); republishing replaces the month's links and removes a case the replaced run opened that nobody touched. `/cases` lists, opens, changes (open, investigating, resolved or approved exception with a reason code, reopen), notes and bulk-assigns or bulk-resolves cases, all or nothing. New permissions `cases:read`, `cases:work`, `rules:read`, `rules:edit`, `mappings:read`, `mappings:edit`.
- Phase 7 rules: `GET /rules` and `/rules/versions`; `POST /rules/preview` re-runs a published month in memory with edited rules and lists the devices that would move and the new headline numbers; `POST /rules` saves them as the next version. Older versions are never changed.
- Phase 7 mapping queue: `GET /customer-aliases/unmapped` lists the latest published month's 3DT companies without an AX customer, with suggestions ranked by shared vehicles, then name similarity; `POST /customer-aliases/bulk` confirms or clears mappings. Later runs put a mapped company's devices under that AX customer in the roll-up; outcomes do not change.
- Web: Cases screen (queue by assignee, bulk assign and resolve, case drawer), Rules & mappings screen (edit, preview, save; mapping queue), and the device drawer's link to its open case. The Playwright acceptance test covers them with axe.

- Phase 6 Trends screen: the KPIs month by month (match % as a line, 3DT only and AX only as bars, and a table naming each month's source: a run or the old history file) and a comparison of two months with a run: how devices moved between outcomes, and which customers now have unexplained devices and which no longer do.
- Devices loads every page of the run in the background (the count shows progress) instead of on scroll; End and Home on a row jump to the last or first device.
- Playwright acceptance test with axe (`npm run e2e`) and the 18,000-device scroll check (`npm run e2e:scroll`), run in CI against the Docker stack. Adds @playwright/test 1.66.1 and @axe-core/playwright 4.14.1 (test-only).
- Phase 6 Reconciliation, Customers and Devices screens. Reconciliation has six tabs (Products, Services, Unexplained, Active-units check, Overdue billing, Probable swaps), each sortable, filterable and exportable for roles with `exports:create` (pick Greece, International or All, then download when ready). Customers lists the roll-up with the flag filter; a row's drawer lists its devices and links to Devices. Devices shows every device of the run in one scrolling list that draws only the rows in view and loads more as you scroll, filtered from the address; a row's drawer shows the 3DT and AX sides side by side and the device's months. j and k move the selected row, Enter opens it, Esc closes a drawer. Adds @tanstack/react-virtual 3.15.4.
- Phase 6 Dashboard screen: a dashboard's widgets for the picked month (KPI cards with the change from the previous month, the outcome bar, the 12-month trend, top customers by gap, the unexplained matrix, the month's imports and a device list), each drawn in SVG with its numbers in text. Click a widget, segment or row to open Devices with the same filters. Edit by dragging or by buttons (move, resize, settings, remove), save with If-Match (a stale save keeps your changes until Reload), copy, share with a person or a role, delete, and reset your copy of the default. Adds react-grid-layout 3.1.0.
- `GET /dashboards/grantees` (`dashboards:share`): the other active users' names and the roles, so any owner can pick whom to share with. No e-mails.
- Phase 6 Imports screen: choose or open a month, drop its files (one upload per file, with the AX business line for a CSV), follow each file to its review, preview it (counts, rows per sheet, issues, change from last month), confirm it or confirm and replace the earlier one, see the month's files with their issues and download the original (Administrator and Billing manager), and start and publish the month's run. A locked month says why it refuses.
- Phase 6 web frame: Greek and English (Greek by default, chosen in the account menu), light, dark or system theme, a menu that shows only the screens a role opens with the user's dashboards (own, shared, default), a collapsible sidebar, and a month picker that uses each month's published run. The screen, month, run and filters are in the address; wrong parts are dropped. Dates are dd/MM/yyyy in Athens time (the audit log stays in UTC). The other analysis screens are placeholders until their slices.
- Phase 6 dashboard API: the widget catalogue (`GET /dashboard-widgets`: seven types, versioned config schemas, the eight filter dimensions), dashboards (`/dashboards`: list, create, read, save with If-Match, delete, copy, reset to the default, share read-only with users or roles), the seeded default layout of plan 7.2, and `POST /runs/{id}/widget-data`, whose counts equal the device grid's with the same filters. New permissions `dashboards:read`, `dashboards:create`, `dashboards:share` and `dashboards:edit_default`; migration 0010 marks a user's own copy of the default. Dashboard and share changes are audited.
- `GET /runs/{id}/devices` filters by `service` and `business_line` (the AX sheet, 41 or 49).

- Phase 5 sign-in: lockout after 5 wrong passwords for an account or 20 from an address in 15 minutes; a CSRF token on every write (`X-CSRF-Token`); TOTP for Administrators with 8 one-time recovery codes; `POST /auth/refresh` (24-hour cap) and `POST /auth/password`. A password change or deactivation ends the user's other sessions.
- Phase 5 administration API: users (`/users`: create, edit, deactivate, roles, one-time set-password links, no e-mail), `GET /roles` and `GET /permissions`, settings (`/settings`, with ETag and If-Match), and the audit log (`GET /audit-log`, filters and cursor pages).
- Audit log: every user, sign-in, setting, period, import, run and export change writes one row in the same transaction, with only allow-listed fields (never a password, hash, token or secret). A failed sign-in stores only the SHA-256 of the e-mail.
- `python -m app.auth.reset_admin`: recover an Administrator who lost their authenticator (`--totp`) or password (`--password`), audited.
- Web: two-factor sign-in, authenticator setup, set-password page, and the Administration section (Users, Roles, Settings, Audit log), shown only to roles that hold its permissions.
- CI: CodeQL code scanning for Python and TypeScript; a test that walks every route for every role against a hand-written permission table.

- Phase 4 runs and results API: `POST /runs` starts a reconciliation of a month's ready imports; the worker runs the engine on staging and stores devices, customers, active-unit findings and overdue lines in one transaction. Publish one run per month (writes its `period_kpi` row; match % is matched by ID or vehicle over 3DT devices), lock and unlock a month (unlock is Administrator only; a locked month refuses uploads, confirm, supersede, runs and publishing). Result endpoints with filters and cursor pages, run-to-run compare, device history, trends. New permissions: `runs:read`, `runs:create`, `runs:publish`, `periods:lock`, `periods:unlock`, `exports:create`.
- `python -m app.db.load_history`: one-off load of `dash_history.csv` into the trend series (`period_kpi`, no run), refusing a file with other columns than `monthly_recon.py` writes.
- Phase 4 exports: xlsx with today's workbook sheets and headers (engine outcome names in the cells) and csv of five views, built by the worker. Spreadsheet cells that start like a formula are written as text.

- Phase 3 schema: every table of plan section 4 (core reference, staging, recon results, review cases, dashboards, audit log, jobs), without euro columns, in Alembic migrations 0002-0005; a checksum list stops an applied migration being edited. The seed adds the five roles and their permissions, rule set 1, the import profiles and the default settings.
- Phase 3 import pipeline: `POST /api/v1/imports` takes `.xlsx` and `.csv` files (UTF-8 or Windows-1253; `,` `;` or tab) with an Idempotency-Key; the worker detects, parses, checks and loads each file into staging in one transaction; then preview (with a diff against last month), confirm and supersede. Also billing periods, the import list, issues, original download (Administrator and Billing manager), import profiles and job status. Uploads live in the `uploads` volume.
- A `real_data` test loads the real November files through the pipeline and times them against the 60 s target.

- Phase 2 reconciliation engine (`app/recon`): one outcome per device for a period (matched by ID, ended line still invoiced, the four rule categories, matched by vehicle, unexplained, AX only), the unexplained split, the active-units check with `g4s_internal`, the customer roll-up with Greece/International tags, overdue-invoice flags and integrity checks. Pure Python, proven on the fixtures with hand-counted golden values; `pytest -m real_data` compares it with the owner's totals.
- `backend/tools/monthly_recon.py`: the pre-portal script the engine replaces, kept for reference.
- Phase 1 parsers (`app/imports`): the 3DT invoice, AX agreements and unit listing are detected from their headers and parsed into typed rows plus issues. Key columns stay text, every AX sheet is read and de-duplicated on (Συμφωνία, Αρ.Γρ.), and a renamed column stops the import with a clear error.
- `backend/tools/make_fixtures.py` and `real_counts.py`: the owner's one-off reference scripts that made the fixtures and the golden counts.
- Anonymised November 2026 fixtures, rule files and golden counts for the fixtures and the real files (`backend/tests/fixtures/EXPECTED.md`); `pytest -m real_data` checks the parsers against the real files on the owner's machine.
- Phase 0 skeleton: `docker compose up` runs Postgres 16, migrations and seed, the API, a stub worker and the web shell at http://localhost:5173.
- `/api/v1/health` and `/api/v1/health/ready`.
- Sign-in with an email and password (argon2id), server-side sessions in an httpOnly cookie, sign-out, `/api/v1/auth/me`, and the `require()` permission guard (401 without a session, 403 without the permission).
- First Alembic migration: users, roles, permissions and sessions in the `core` schema; `python -m app.db.seed` creates the first administrator.
- Web shell: sign-in form, sidebar, API status.
- CI: lint, types, tests, `pip-audit`, `npm audit` and a compose smoke test.

### Security

- Administrators need a second factor (ADR 0005, updated 2026-12-21).
- Postgres refuses UPDATE and DELETE on `audit.audit_log` for the app's role.

