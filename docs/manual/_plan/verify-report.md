# Manual verification report

2026-12-23, against code at 67d61a5 (main). Scope: whole manual (`docs/manual/01`–`04`, `README.md`). No manual file was edited.

## What was and was not tested

| Step | Result |
|---|---|
| 1. `python3 scripts/check_manual.py docs/manual` | **Not run.** The script does not exist in the repo or in the manual-verify plugin folder |
| 2. Inventory vs manual coverage | Done, by reading (section B) |
| 3. Replay procedures against the running app | **Not tested.** The running stack (`billing-portal-*`) was built 2026-12-20. Its API serves only `/health` and the Phase 0 sign-in routes; the 66 other paths in `frontend/openapi.json` (imports, runs, cases, dashboards, users, settings...) are missing from the live API. A replay would test old code. It also needs a sign-in, and the credentials are only in `.env`, which I may not read. Checked unauthenticated only: `/api/v1/health/ready` gives ready, `/api/v1/auth/me` gives 401, `:8000/api/docs` and `:5173/` give 200 |
| 4. Installation in a clean container or VM | **Not tested.** No clean VM available; starting a second Compose project was not approved |
| 5. Settings and defaults against code | Done (section C) |

So every procedure in Parts 1, 3 and 4 is still **unverified against a running app**. The findings below come from reading the code.

## A. Findings

Severity: **High** = the manual tells the reader to do something the product cannot do. **Medium** = wrong or misleading detail. **Low** = missing or imprecise.

| # | Severity | File and section | Problem | Proposed fix |
|---|---|---|---|---|
| 1 | High | 03 §3.3 Step 9; 02 §2.2 step 8, §2.5; 03 §3.10 "locked"; 04 §4.10 last row; shots U-15 | Lock and unlock have **no button** in the web app. Nothing in `frontend/src` calls `/periods/{p}/lock` or `/unlock`; they are API-only (`periods.py:111,131`). The screens only *show* a month as locked | Say lock and unlock are done through the API for now, with the `curl` lines from the README (`POST /api/v1/periods/2026-11/lock`, `.../unlock` as Administrator). Change shot U-15 to "a locked month on Imports" only. Or decide to add a button (a code change, not a doc change) |
| 2 | High | 03 §3.1 item 3; inventory F3; shot U-02 | The account menu has **no change-password** option. `UserMenu.tsx` has language, theme and sign-out only. `POST /auth/password` exists in the API but no screen calls it | Remove "change password" from the menu text and shot U-02. Say a user changes a password through a set-password link from an Administrator (or the API) |
| 3 | Medium | 03 §3.1 item 5 ("extended while you work") | The web app never calls `POST /auth/refresh` (no use in `frontend/src`), so a session ends 8 hours (`session_ttl_minutes`) after sign-in, however active the user is | Say "A session lasts 8 hours (setting `session_ttl_minutes`); then sign in again." Keep the 24-hour cap only in the admin settings table |
| 4 | Medium | 04 §4.9 "To lift one sooner ... or issue a set-password link" | A set-password link does not clear sign-in failures. The lock is counted from failures in the window, keyed on the e-mail hash (`auth/service.py:142`), and the reset does not record a success | Delete "or issue a set-password link". Keep "wait for the window to pass" and "lower or raise the setting temporarily (audited)" |
| 5 | Medium | 03 §3.6 item 3; 02 §2.6 | "Edit the default (it saves as your own copy)" is wrong for an **Administrator**: with `dashboards:edit_default` a save changes the system default for everyone (`dashboards.py:4,99`) | Add: "An Administrator saving the default changes it for everyone." Put the same line in Part 4 |
| 6 | Medium | 03 §3.3 intro ("Analyst does steps 1 to 2 ...") | Step 2 includes opening a month, which needs `periods:create` (Administrator, Billing manager). The Analyst can upload to an open month only | Say "Analyst: uploads to a month a Billing manager has opened; cannot open, confirm, publish or lock" |
| 7 | Medium | 03 §3.3 Step 8; 02 §2.9 | "Pick the region **and the format**" is wrong: the Export button asks only for the region. The format follows the screen: Products, Services and Swaps give the `.xlsx` workbook; Unexplained, Active-units check, Overdue and Customers give a `.csv` of that view (`reconciliation/tabs.tsx`, `CustomersScreen.tsx`). The `devices` CSV view is API-only | Replace with that per-screen list; mention the API for the devices CSV |
| 8 | Medium | 03 §3.4 AI summary ("written in Greek or English") | It is written in the **current interface language**; there is no separate choice (`SummaryPanel.tsx:41`). The button is "Write summary". A summary from before the month's last publish is marked as possibly out of date | Say so, and use the real label |
| 9 | Low | 03 (missing), README review notes, inventory F9 | Downloading an original file **is** in the UI: the Imports history has a "Download <file>" link (`imports/History.tsx:66`) for `imports:download` (Administrator, Billing manager). The manual says this is unconfirmed | Add a line to 03 §3.3 Step 3 and to the role table in 02; remove the review note. Warn that the file holds personal data |
| 10 | Low | 04 §4.1 / §4.9 | Missing: 5 wrong authenticator codes lock the code step separately, for the same window (`service.py:176-184`). A correct password does not lift that lock. The message is "That code is wrong. Check the clock on your phone, then try the newest code." | Add one paragraph to 4.1 and a row to 03 §3.10 |
| 11 | Low | 04 §4.6 | The environment table leaves out `DATABASE_URL`, `DB_CONNECT_TIMEOUT_S` (5), `TOTP_ISSUER` ("Billing Consolidation Portal"), `AI_SUMMARY_TIMEOUT_S` (120) and `API_PROXY_TARGET` (dev) | Add them, or say the table lists only what an installer sets |
| 12 | Low | 03 §3.10 | Messages from the UI itself are not listed. Examples: "This month is locked; files can't be added"; "This month is locked: files, runs and publishing are refused"; "Preview the rules as they are now before saving."; "Someone saved a newer version. Reload the rules and make the change again."; "Cannot reach the API. Check that it is running, then reload the page." | Add them with the exact `en.json` text |
| 13 | Low | 03 §3.10 rules row | The stale-rules text is paraphrased | Use the `en.json` text (#12) |
| 14 | Low | 04 §4.3 | It says to change a grant "the project must change and reseed it". The UI wording is "Roles and their permissions are fixed. Assign roles to people on the Users page." | Use that wording; the reseed advice is a developer task, so move it to a note |
| 15 | Low | 01 §1.4 Power BI; README review notes | `docs/deployment.md` has no section 7, yet the project README links to it | Not a manual fix: the deployment guide needs the section, or the README link needs changing. Keep the warning until then |
| 16 | Low | 01 §1.1 Browser | Unsupported claim ("current Chrome, Edge or Firefox"). CI runs Playwright on Chromium only | Say "tested on Chromium (CI); other browsers untested" |
| 17 | Low | all parts | The UI opens in Greek, and the manual quotes English labels | Add one line at the top of Part 3 saying where to switch to English; Greek labels can come from `el.json` later |

## B. Coverage: inventory items not, or barely, documented

| Item | Where it should go |
|---|---|
| Original-file download (F9) | 03 §3.3, 02 §2.4 (finding 9) |
| Import issue codes by name (`missing_columns`, `period_mismatch`, `csv_encoding`, ...) | 03 §3.10 or an appendix; the full row-level list is still not inventoried |
| The two-factor code lock (F2) | 04 §4.1 (finding 10) |
| `dashboards:edit_default` (Administrator edits the default) | 02 §2.6, 04 §4.3 (finding 5) |
| Device history across runs (`/devices/{key}/history`, shown in the drawer as "the device's months") | covered in short; fine |
| `jobs:read`, `profiles:read`, import profiles | API-only; listed in 04 §4.3 only. Fine |
| Ended AX lines (`/runs/{id}/ended-lines`, ADR 0002) | Not in the manual or the inventory. Check whether a screen shows it |
| Outcome glossary | Missing (already a review note) |
| Screens: all nine in `route.ts` appear in the manual | none missing |
| Roles: all five covered | none missing |
| Settings: all nine in `settings_catalog.py` covered | none missing |

## C. Settings and defaults checked against code

All the values below match their source.

| Value in manual | Source checked |
|---|---|
| The nine settings, their defaults, ranges and decimals | `backend/app/settings_catalog.py:29-53` |
| Lockout 5 / 20 / 15 min; session 480 min | `settings_catalog.py`; `auth/service.py:115-118` |
| `PUBLIC_BASE_URL` http://localhost:5173, `COOKIE_SECURE` true, `LOG_LEVEL` INFO, `AI_SUMMARY_MODEL` claude-opus-5-5, `IMPORT_WATCH_DIR` and `AI_SUMMARY_PROVIDER` off in code | `backend/app/config.py` |
| `AI_SUMMARY_PROVIDER` anthropic in Docker, `DATABASE_ROLE` portal_app, `UPLOAD_DIR` /srv/uploads, Postgres 16, trial DB password `portal` | `docker-compose.yml` |
| `KEEP_DAYS` 35 | `deploy/backup.sh:10` |
| `TLS_DIR` deploy/tls, `BACKUP_DIR` /var/backups/portal, ports 80/443 | `deploy/compose.prod.yml` |
| AX business lines 41 monitoring, 49 subscriptions | `backend/app/imports/profiles.py:132` |
| Python 3.13, Node 26 | `backend/pyproject.toml`, `frontend/package.json` |
| UI labels "Not an AX file", "Confirm and replace import #N", "Start run", "Publish", "Reload", "Reset to the default", "Open in Devices", "Export", "Preview", "Mappings", "(not published)", "Too many attempts. Try again in N minutes." | `frontend/src/i18n/en.json` |

Not checked: nginx's 510 MB limit (one line seen earlier, not re-read), the speed figures (copied from `docs/deployment.md`), and the restore commands (from `docs/deployment.md`, not run).

## E. Replay, 2026-12-23 (after draft 2)

Run on a throwaway Compose project `manual-check` built from 67d61a5: empty database, the anonymised fixtures in `backend/tests/fixtures/`, a test Administrator and four test users, AI summary on with no key. The owner's `.env` was not used. Steps were driven through the API (scripts in the session scratchpad); the screens were **not** checked, because the selected Chrome browser could not reach the stack.

### E1. Matched the manual

| Part / section | Checked |
|---|---|
| 1 §1.2 | `docker compose up --build` on an empty database: all services up, health `ready`, `/auth/me` 401 (with another env file and ports, see E2 #18) |
| 4 §4.1 | Enrolment returns an `otpauth://` link (issuer "Billing Consolidation Portal"); wrong first code gives "That code is not right"; 8 recovery codes; later sign-ins need a code |
| 4 §4.2 | Set-password link points at `PUBLIC_BASE_URL`, expires in 24 h, works once ("This link is invalid or has expired" on reuse); "That e-mail is already in use"; "You cannot change your own roles" |
| 3 §3.1 | Session cookie lasts 8 h (28,797 s) |
| 3 §3.3 steps 2–5 | Analyst cannot open a month (403); upload before opening: "Period 2026-11 is not open; open it first"; "already open"; `.xls` refused with the documented text; the three fixtures import to *needs_review*; duplicate: "ax.xlsx was already imported"; run before confirming: "No ready import of 2026-11 for: invoice_3dt, ax, unit_listing"; Analyst cannot confirm or publish (403); Billing manager confirms, publishes; run succeeds with `integrity_ok` |
| 3 §3.3 Step 3 | Original download: Billing manager 200, Analyst 403 |
| 2 §2.3, 3 §3.8 | Viewer: unpublished run 404 ("Run not found"), published run 200, no cases, no export (403). Auditor reads the published run |
| 2 §2.7 | Publishing opened 34 cases |
| 3 §3.3 Step 8 | Analyst export, region Greece: `Reconciliation_2026-11_Greece.xlsx`, 188 rows, downloads |
| 3 §3.3 Step 9 | The manual's exact `curl` lines work: Billing manager locks (200); without the CSRF header 403 "Missing or wrong CSRF token"; locked month refuses upload and run ("Period 2026-11 is locked"); Billing manager cannot unlock (403); Administrator, with the manual's `totp/verify` line, unlocks (200) |
| 4 §4.9 | After 5 wrong passwords the right one is refused (401); a set-password link does **not** lift it; raising `lockout_max_email_failures` to 10 does |
| 4 §4.4 | Ranges served match the table; "lockout_window_minutes must be from 5 to 1440"; Billing manager reads but cannot edit (403); all nine settings listed |
| 2 §2.6, 3 §3.6 | Analyst saving the default gets a new dashboard (own copy); Administrator saving it renames the system default, which the Viewer then sees |

### E2. New findings from the replay

| # | Severity | File and section | Problem | Proposed fix |
|---|---|---|---|---|
| 18 | High | 01 §1.2, §1.3 (`POSTGRES_PASSWORD`) | A database password containing `@` (and likely `: / ? # %`) breaks start-up: Compose writes it unencoded into `DATABASE_URL`, `migrate` fails with "Name or service not known", and API, worker and web never start. Found on the owner's own stack | Say: "letters and digits only; no `@ : / ? # %`". Better also fix it in code or Compose (a separate change) |
| 19 | Low | 04 §4.1 | An authenticator code is accepted once: the same code a second time inside its 30-second window is refused. Someone who signs in twice quickly must wait for the next code | Add one sentence |
| 20 | Low | 04 §4.4 | Stale save message not quoted: "The setting was changed by someone else; reload it and try again" (412) | Add to 4.4 |
| 21 | Low | 01 §1.4, 04 §4.10 | With no key the summary fails with "PermanentJobError: no Anthropic API key is set (ANTHROPIC_API_KEY)". The internal class name leaks into the user text | Quote it in the manual; consider a plainer message in code (separate change) |

### E2b. Screens, checked in Chrome on this computer

Matched the manual:
- **Sign-in and menus:** the sign-in page opens in Greek. The account menu holds Language, Theme and Sign out, with no change-password option. Switching to English works and is kept in the browser.
- **Billing manager:**
  - the menu has every screen, and Administration shows only Roles and Settings;
  - the Roles page shows the "fixed" sentence and a grid that matches 04 §4.3;
  - the Imports screen shows "Open a month", the three sources Ready, "Start run", "Publish", a Download link per file, and **no Lock button**;
  - after locking through the API and reloading, it shows "This month is locked: files, runs and publishing are refused" and "This month is locked; files can't be added", and the actions are gone.
- **Reconciliation:**
  - Export on Products gives "Download Reconciliation_2026-11_Greece.xlsx (188 rows)", with the region chosen next to the button;
  - the summary panel shows "Write summary", then "The last attempt failed: PermanentJobError: no Anthropic API key is set (ANTHROPIC_API_KEY)".
- **Rules:** Preview and a disabled save button, with "Preview the rules as they are now before saving."
- **Viewer:**
  - the menu has Dashboards, Reconciliation, Customers, Devices and Trends only;
  - a link to unpublished run 2 is changed to run 1;
  - there is no Export button.

| # | Severity | File and section | Problem | Proposed fix |
|---|---|---|---|---|
| 22 | Low | 02 §2.5, 03 §3.3 Step 8 table, 03 §3.4 | The sixth Reconciliation tab is "Probable swaps", not "Swaps" | Use "Probable swaps" |
| 23 | Low | 03 §3.3 Step 9 | After locking or unlocking through the API, an open Imports screen keeps showing the old state until the page is reloaded | Add "Reload the page to see the change" |
| 24 | Low | 03 §3.7 | The save button is "Save as new version", the note box is "What changed" and the month box is "Preview on"; Preview is off until a month is chosen | Use these labels |
| 25 | Low | 03 §3.3 Step 8 | The region is a list next to the Export button, not a question after clicking | Reword: "choose the region next to Export, then Export" |

### E2c. Screens, found while taking the screenshots (2026-12-23)

Checked in Chrome on the throwaway stack as Billing manager, Viewer, Auditor and Administrator. These matched: customer and device details, Devices filtered by outcome, Trends, the Cases queue and details, resolving with a reason and a note, Rules preview ("No device would change outcome."), Mappings, the locked Imports screen after a reload, the Viewer's menu and Reconciliation (no Export, no Write summary), the Auditor's audit log with before and after values, Settings read-only for a Billing manager (fields read-only, no Save), and the Share dialog on an own dashboard. A locked account answers "Wrong email or password" even to the right password, as Part 3 and Part 4 say.

| # | Severity | File and section | Problem | Proposed fix |
|---|---|---|---|---|
| 26 | Low | 04 §4.1 | Two-factor set-up first shows a "Show my setup key" button; the key and the "Open in my authenticator app" link appear only after it is clicked | "Choose **Show my setup key**, then add the key to your authenticator app" |
| 27 | Low | 04 §4.4 | A value below the range is stopped by the browser first ("Value must be greater than or equal to 5."); the server's "... must be from 5 to 1440" is seen only if the browser check is bypassed | Quote the browser message, keep the server one as the fallback |
| 28 | Medium | 03 §3.3 Step 2 | Dropped files are not sent at once: they are listed as "Ready to send" until **Send N files** is clicked. "Each file is sent on its own" is still true after that | Add "then choose **Send N files**" to step 2 |
| 29 | Low | 03 §3.5 (Cases) | The case details have a **Reason** list next to State; Save stays off until a reason is chosen for Resolved. Reasons: Billed in AX, Not billable, Terminated, Duplicate, Other | Name the Reason list and the five reasons |
| 30 | Low | 03 §3.6 | The **Share** button appears only on your own dashboards (not on the default) | Say "on your own dashboard, choose **Share**" |
| 31 | Low | 03 §3.4, 04 §4.6 | The audit log shows "User 5", not names; the Auditor's menu also has Imports and Rules & mappings (read-only) and Administration with Roles and Audit log | State both |
| 33 | Medium | 03 §3.4 (Trends) | Comparing is "Compare two months" with **From** and **To** month lists, not "pick a run". It shows "New unexplained", "Resolved", and a Before / After / Devices table; a device missing from a month shows as "Not in that run" | Reword the Trends bullet with these labels |
| 34 | Low | 04 §4.10 (Logs) | Only the app's own lines are JSON. The web server's request lines are plain text, such as `INFO: 127.0.0.1:56860 - "GET /api/v1/health/ready HTTP/1.1" 200 OK` | Say "the app's own lines are JSON; request lines are plain text" |
| 35 | Low | 03 §3.7 step 4 | The stale-version refusal reads "Someone saved a newer version. Reload the rules and make the change again." It appears at the top of the rules, not by **Save as new version**, so after clicking Save nothing seems to happen until you scroll up | Quote the message and say where it appears; moving it next to the button is a code change |
| 36 | Low (code, not manual) | — | Esc does not close the account menu; in dashboard edit mode the widget buttons wrap over the KPI cards and hide their titles | Separate UI change, if wanted |
| 32 | Low (code, not manual) | — | Trends with only one month draws full-width bars and a single dot; KPI cards on the dashboard show scrollbars at this window width; the AI error text shows the internal class name to Viewers too (see #21) | Separate UI change, if wanted |

### E3. Not tested

- **Screens not opened:** none of the planned ones. Opened in the second screenshot session: the set-password page, confirm and replace, comparing two months, conflicting saves (two tabs), keyboard keys (j, Enter), a number card opening Devices with the same count, and the Greek dashboard. Not checked: every Greek label.
- Production stack (`deploy/compose.prod.yml`, nginx, TLS), backup, restore drill and restore: no clean VM.
- Folder import, Power BI views, saving a rules version, confirming a mapping.

## D. To finish verification

1. Rebuild the local stack on HEAD (`docker compose up --build`) and give me a sign-in for a **test** database with only fixture data. Then I replay Parts 3 and 4 in the browser.
2. A clean VM or a throwaway Compose project name, to replay Part 1.
3. Supply or approve `check_manual.py`, or drop that step.
