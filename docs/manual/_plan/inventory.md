# Manual inventory: Billing Consolidation Portal

Built 2026-12-23 from the code at commit 67d61a5 (main) plus uncommitted edits to `.env.example` and `.vscode/settings.json`.
Every row names its source. "Verify" marks a fact I read from code or docs but did not run.

## 1. Prerequisites and supported versions

| Item | Value | Source |
|---|---|---|
| Server OS | Linux VM, EU, 2 vCPU / 4 GB RAM / 40 GB disk (enough for 24 months) | docs/deployment.md §1 |
| Docker Engine + Compose plugin | 2.24 or later | docs/deployment.md §1 |
| Dev machine Docker | Docker Desktop | README "Run everything with Docker" |
| PostgreSQL | 16 (image `postgres:16-alpine`) | docker-compose.yml |
| Python (backend) | `>=3.13,<3.14` | backend/pyproject.toml |
| Node (front end, dev only) | `>=26` (image `node:26-alpine`) | frontend/package.json, frontend/Dockerfile |
| uv | needed for local (non-Docker) development | README "Develop locally" |
| DNS name + TLS cert/key (`fullchain.pem`, `privkey.pem`) | production only, from the company CA | docs/deployment.md §1, deploy/compose.prod.yml |
| Open ports | 80 and 443 to staff only; dev stack listens on 127.0.0.1:5173 (web), :8000 (API), :5432 (Postgres) | docs/deployment.md §1, docker-compose.yml |
| Backup folder on another disk, copied off host nightly | production | docs/deployment.md §1, §4 |
| Browser | not stated anywhere. Open question Q3 | - |
| Source files | 3DT invoice, AX agreements (every sheet), unit listing; `.xlsx` or `.csv`; `.xls` refused | README; backend/app/api/v1/imports.py:182 |
| Authenticator app (TOTP) | Administrators only | docs/decisions/0005-sign-in.md; README |
| Claude Console API key | optional, for the AI summary | .env.example; docs/decisions/0007 |
| Hosting | **not yet approved** (ADR 0004 proposed). No real files on any host before approval | docs/deployment.md intro |

## 2. Screens and routes

The web app uses the URL hash. `#/<screen>[/<rest>]?period=YYYY-MM&run=N&<filters>`. Source: frontend/src/route.ts. Unknown screens fall back to Dashboards. Filters: customer, company, product, service, region, business_line, unit_status, outcome.

Menu visibility: frontend/src/frame/Sidebar.tsx. Role grants: backend/app/auth/permissions.py.
Roles: Adm = Administrator, BM = Billing manager, An = Analyst, Vw = Viewer, Au = Auditor.

| Screen | Route | Opens with | Adm | BM | An | Vw | Au |
|---|---|---|---|---|---|---|---|
| Sign-in | (before session) | none | all | all | all | all | all |
| Set-password page | `/set-password` + token in fragment | one-time link | all | all | all | all | all |
| Two-factor set-up (Enrol) | shown after first sign-in | Administrators only | x | | | | |
| Two-factor code step | shown at later sign-ins | Administrators only | x | | | | |
| Dashboards (list = default) | `#/dashboards` | dashboards:read | x | x | x | x | x |
| One dashboard | `#/dashboards/<id>` | dashboards:read | x | x | x | x | x |
| Reconciliation | `#/reconciliation/<tab>` tabs: products (default), services, unexplained, active-units, overdue, swaps | runs:read | x | x | x | x* | x* |
| Customers (+ drawer) | `#/customers` | runs:read | x | x | x | x* | x* |
| Devices (+ drawer) | `#/devices` | runs:read | x | x | x | x* | x* |
| Trends | `#/trends` | runs:read | x | x | x | x* | x* |
| Cases (+ drawer) | `#/cases`, `#/cases/<id>` | cases:read | x | x | x | | x (read only) |
| Imports | `#/imports?period=` | imports:read | x | x | x | | x (read only) |
| Rules & mappings | `#/rules` (rules page) and `#/rules/mappings` | rules:read or mappings:read | x | x | x (reads rules, edits mappings) | | x (read only) |
| Administration → Users | `#/admin/users` | users:manage | x | | | | |
| Administration → Roles | `#/admin/roles` | roles:read | x | x | | | x |
| Administration → Settings | `#/admin/settings` | settings:read (edit: settings:edit) | x | x (read) | | | |
| Administration → Audit log | `#/admin/audit` | audit:read | x | | | | x |

`*` Viewer and Auditor see published runs only; an unpublished run is a 404 to them (README "Reconcile, publish and export").
Note on Analyst: `_REVIEW_WORK` includes `rules:read`, so the Analyst reads rules and edits mappings, but cannot edit rules (permissions.py:39-41).
Billing manager sees Administration (Roles and Settings, read-only) because `roles:read` and `settings:read` open those pages.

Other UI pieces: account menu (language Greek/English `portal.lang`, theme `portal.theme`, sign-out, change password), month picker (PeriodPicker), collapsible sidebar (`portal.sidebar`), keyboard keys j / k / Enter / Esc (Devices also Home / End).
Sources: README "The web app"; frontend/src/frame/*.

## 3. Features

Entry point = where a user starts. Permission = what the server checks.

| # | Feature | Entry point | Permission (roles) | Source files |
|---|---|---|---|---|
| F1 | Sign in, lockout, session (8 h, max 24 h) | sign-in page | none | backend/app/api/v1/auth.py; frontend/src/auth/ |
| F2 | Two-factor (TOTP) with 8 recovery codes | first/later Administrator sign-in | Administrator | auth.py; frontend/src/auth/Enrol.tsx, SecondStep.tsx; ADR 0005 |
| F3 | Change own password | API only (`POST /auth/password`); no screen | any signed-in user | auth.py:135 |
| F4 | Set password from a one-time link (24 h, once) | link given by an Administrator | token | auth.py:206; frontend/src/auth/SetPassword.tsx |
| F5 | Open a billing month | Imports → month bar | periods:create (Adm, BM) | api/v1/periods.py; frontend/src/imports/MonthBar.tsx |
| F6 | Upload files (drag/drop, several at once, CSV needs AX business line 41 or 49) | Imports → dropzone | imports:create (Adm, BM, An) | api/v1/imports.py; frontend/src/imports/Dropzone.tsx |
| F7 | Follow an import (stages, issues, preview, diff vs last month) | Imports list / preview | imports:read | imports.py; Preview.tsx, BatchStage.tsx |
| F8 | Confirm an import; confirm and replace (supersede) | Imports → preview | imports:confirm (Adm, BM) | imports.py:459, :499 |
| F9 | Download an original uploaded file | Imports → history, "Download" link | imports:download (Adm, BM) | imports.py:355 |
| F10 | Folder import (watch dir, every 5 min, moves to processed/ or failed/) | server setting `IMPORT_WATCH_DIR` | none (no user) | backend/app/folder_import.py; deploy/compose.folder-import.yml |
| F11 | Start a reconciliation run | Imports → Start run | runs:create (Adm, BM, An) | api/v1/runs.py:158 |
| F12 | Publish a run | Imports → Publish | runs:publish (Adm, BM) | runs.py:230 |
| F13 | Lock / unlock a month | API only; screens only show the lock | lock: Adm, BM. unlock: Adm only | periods.py:111, :131 |
| F14 | Reconciliation tabs: products, services, unexplained, active-units check, overdue billing, swaps | Reconciliation | runs:read | frontend/src/reconciliation/; api/v1/results.py |
| F15 | Customers view + drawer, "Open in Devices" | Customers | runs:read | frontend/src/customers/ |
| F16 | Devices grid (scroll, filters, drawer with 3DT/AX/unit sides and history) | Devices | runs:read | frontend/src/devices/ |
| F17 | Trends: KPI series, compare two months | Trends | runs:read | frontend/src/trends/; api/v1/trends.py, compare.py |
| F18 | Export xlsx / csv (views: devices, customers, unexplained, active-findings, overdue; region greece / international / all) | Export button on analysis screens | exports:create (Adm, BM, An) | api/v1/exports.py; frontend/src/analysis/ExportButton.tsx; backend/app/exports |
| F19 | Dashboards: seven widget types, edit, copy, share (person or role), delete, reset default, click-through | Dashboards | read: all. create/share: Adm, BM, An, Vw. edit default: Adm | api/v1/dashboards.py, dashboard_widgets.py, widgets.py; frontend/src/dashboards/ |
| F20 | Review cases: queue, assign, bulk, note, resolve (billed_in_ax, not_billable, terminated, duplicate, other) | Cases | read: cases:read. work: cases:work (Adm, BM, An) | api/v1/cases.py; frontend/src/cases/ |
| F21 | Classification rules: view versions, preview, save new version | Rules & mappings | read: rules:read. edit: rules:edit (Adm, BM) | api/v1/rules.py; frontend/src/rules/RulesPage.tsx |
| F22 | Customer mappings: unmapped 3DT companies with suggestions, confirm, clear | Rules & mappings → Mappings | read: mappings:read. edit: mappings:edit (Adm, BM, An) | api/v1/customer_aliases.py; MappingsPage.tsx |
| F23 | AI monthly summary (counts only; off unless provider set) | Reconciliation screen | ask: runs:create (Adm, BM, An). read: runs:read | api/v1/summaries.py; app/ai_providers.py; ADR 0007 |
| F24 | Power BI reporting views | outside the web app: DB login `portal_reporting` | DB role | migration 0012; deploy/compose.reporting.yml; docs/deployment.md §7 (not found in the file I read; Q6) |
| F25 | Users admin: add, rename, change roles, deactivate, issue set-password link | Admin → Users | users:manage (Adm) | api/v1/users.py; frontend/src/admin/Users.tsx |
| F26 | Roles view (read-only) | Admin → Roles | roles:read | api/v1/roles.py |
| F27 | Settings view/edit | Admin → Settings | settings:read / settings:edit | api/v1/settings.py; settings_catalog.py |
| F28 | Audit log | Admin → Audit | audit:read (Adm, Au) | api/v1/audit_log.py |
| F29 | Retention purge (daily, in worker) | automatic | none | worker.py; docs/deployment.md §6 |
| F30 | Health check | `GET /api/v1/health/ready` | none | api/v1/health.py |

## 4. Configuration

### 4a. Environment (`.env`, from `.env.example`)

| Name | Default | Effect | Source |
|---|---|---|---|
| POSTGRES_DB / POSTGRES_USER | portal / portal | database name and owner | docker-compose.yml |
| POSTGRES_PASSWORD | `portal` in compose if unset; **must set** | DB password | .env.example; docker-compose.yml |
| ADMIN_EMAIL / ADMIN_PASSWORD | none | first Administrator, created once by `migrate`, never reset by changing later; password 12+ chars | .env.example; README |
| TOTP_ENCRYPTION_KEY | none | Fernet key for TOTP secrets. Without it, set-up is refused. If lost, every Administrator must re-enrol | README; config.py |
| LOG_LEVEL | INFO | log level; logs are JSON on stdout | config.py |
| COOKIE_SECURE | true | Secure cookies; fine on http://localhost | config.py; .env.example |
| PUBLIC_BASE_URL | http://localhost:5173 | base of set-password links | config.py |
| DATABASE_URL | local default | SQLAlchemy URL | config.py |
| DATABASE_ROLE | `portal_app` in Docker | app role may add but never change audit rows | docker-compose.yml |
| UPLOAD_DIR | `/srv/uploads` (volume `uploads`) | originals by SHA-256, exports | docker-compose.yml |
| AI_SUMMARY_PROVIDER | `anthropic` in Docker; empty = off; code default off | switches AI summary | docker-compose.yml; config.py |
| ANTHROPIC_API_KEY | empty | needed for summaries; without it a request fails with a "key is missing" message | .env.example |
| AI_SUMMARY_MODEL | claude-opus-5-5 | model | docker-compose.yml |
| AI_SUMMARY_TIMEOUT_S | 120 | timeout | config.py |
| IMPORT_WATCH_DIR | unset (off) | folder import root | config.py; compose.folder-import.yml |
| TOTP_ISSUER | Billing Consolidation Portal | name shown in the authenticator app | config.py |
| DB_CONNECT_TIMEOUT_S | 5 | DB connect timeout | config.py |
| BACKUP_DIR | /var/backups/portal | backups, WAL archive | docs/deployment.md; compose.prod.yml |
| TLS_DIR | deploy/tls | folder with fullchain.pem, privkey.pem | compose.prod.yml |
| KEEP_DAYS | 35 | backup retention in backup.sh | docs/deployment.md §4 |
| API_PROXY_TARGET | http://api:8000 | dev web proxy | docker-compose.yml |
| E2E_BASE_URL | http://localhost:5173 | browser tests only | README |

### 4b. Settings in the web app (Administration → Settings)

Source: backend/app/settings_catalog.py. Only an Administrator edits (settings:edit); saves need If-Match; each save is audited as `setting.update`.

| Key | Default | Range | Effect |
|---|---|---|---|
| silent_unit_days | 90 | 1–36500 | a unit with no data for longer than this is silent |
| upload_max_mb | 50 | 1–500 | largest accepted upload (nginx allows 510 MB in front) |
| overdue_grace_days | 0 | 0–365 | stored; **nothing reads it yet** (catalogue comment) |
| match_pct_alert | 0 | 0–100, 2 decimals | stored; **nothing reads it yet** |
| lockout_max_email_failures | 5 | 3–20 | failures per account that lock it |
| lockout_max_ip_failures | 20 | 5–200 | failures per address that give 429 |
| lockout_window_minutes | 15 | 5–1440 | counting window and lock length |
| retention_months | 24 | 13–120 | months files and people-naming rows are kept |
| session_ttl_minutes | 480 | 15–1440 | session length without refresh; never past 24 h |

## 5. Admin tasks

| Task | How | Source |
|---|---|---|
| First install (dev) | `cp .env.example .env`, fill 4 values, `docker compose up --build`, open :5173 | README |
| First install (production) | clone to /srv/portal, fill .env, `docker compose -f docker-compose.yml -f deploy/compose.prod.yml up -d --build`, check health | docs/deployment.md §2 |
| Create user | Admin → Users | README |
| Change roles / deactivate | Admin → Users. You cannot change your own roles | users.py:73 |
| Set-password link (new user or forgotten password) | Admin → Users; copy and send yourself, no e-mail; works once, 24 h | README |
| View roles | Admin → Roles (read-only; roles are seeded, not editable in the UI) | README; permissions.py |
| Change settings | Admin → Settings | settings_catalog.py |
| Recover an Administrator (lost authenticator or password) | `python -m app.auth.reset_admin --email X --totp` or `--password`; Docker: `docker compose run --rm migrate python -m app.auth.reset_admin ...` | README |
| Upgrade | `deploy/backup.sh`, `git pull`, `docker compose ... up -d --build`; migrations run first and only add | docs/deployment.md §3 |
| Backup | cron 02:00 `deploy/backup.sh`: dump, roles, uploads, Sunday base backup; 35 days kept; copy off host | docs/deployment.md §4 |
| Restore drill | cron 04:00 on the 1st `deploy/restore_drill.sh`; `FAILED` line needs action same day | docs/deployment.md §4 |
| Restore onto clean host / point in time | docs/deployment.md §5 | same |
| Logs | `docker compose ... logs -f api worker`; JSON lines; no IMEI/SIM/plate/customer names at INFO+ | docs/deployment.md §6 |
| Audit log | Admin → Audit (UTC) | README |
| Monitoring | `GET /api/v1/health/ready` | docs/deployment.md §6 |
| Retention | automatic daily; audited as `retention.purge` | docs/deployment.md §6 |
| Folder import | set IMPORT_WATCH_DIR via compose.folder-import.yml; layout `<dir>/2026-11/[41\|49/]` | README |
| Power BI | `reporting` views, login with role `portal_reporting` | README; docs/deployment.md "section 7" |
| Turn AI summary on/off | `AI_SUMMARY_PROVIDER` and `ANTHROPIC_API_KEY` in .env, then rebuild | README |
| Reload historic KPIs | `python -m app.db.load_history dash_history.csv` | README |

## 6. Messages a user can hit

Wording is from the API (RFC 7807 "detail"). The UI is Greek by default; Greek strings live in frontend/src/i18n (not read yet, Q4).

| Message | Cause | Source |
|---|---|---|
| `Period YYYY-MM is not open; open it first` | upload or run before the month exists | imports.py:106; runs.py:98 |
| `Period YYYY-MM is locked` / `The period is locked` | month locked: uploads, confirm, supersede, runs, publish refused | imports.py:108,472,508; runs.py:100 |
| `Period YYYY-MM is already open` | opening a month twice | periods.py:59 |
| `<file>: only .xlsx and .csv files can be imported (save an .xls as .xlsx)` (415) | wrong file type | imports.py:187 |
| `<file>: larger than N MB` (413) | over `upload_max_mb` | imports.py:65 |
| `<file> was already imported` (409, links to first batch) | same SHA-256 already live | imports.py:121 |
| `<a> is the same file as <b>` | same file twice in one upload | imports.py:113 |
| `A file in this upload was just imported` | race with another upload | imports.py:230 |
| `This Idempotency-Key was used for a different upload` (422) | API clients only | imports.py:210 |
| `ax_entity must be one of 41, 49` (422, verify list) | CSV AX line wrong | imports.py:180 |
| Import issue codes: `missing_columns`, `unknown_source`, `invoice_period_unreadable`, `period_mismatch`, `period_required`, `ax_entity_required`, `snapshot_missing`, `too_large`, `csv_encoding` | file-level checks in the import pipeline; shown on the preview "issues" list | backend/app/imports/*.py (the full list also includes row-level checks; Q5) |
| `The import has not been loaded yet` | preview before the worker finished | imports.py:425 |
| `Only a ready import can be superseded` / `The replacement has not loaded` | replace flow | imports.py:511,518 |
| `The original file is no longer kept` | past retention | imports.py:366 |
| `No ready import of YYYY-MM for: <sources>` (409) | start run before all three sources are Ready | runs.py:112 |
| `A run of YYYY-MM is already queued or running` | one run per month at a time | runs.py:105 |
| `The run has no results; it is <status>` | open results of a run not finished | results.py:158 |
| Run not found (404) | no such run, or unpublished run for Viewer/Auditor | runs.py:214 |
| `The export is not ready; it is <status>` / `The export file is no longer kept` | export polling | exports.py:132,135 |
| `The AI summary is off on this server` / `YYYY-MM has no published run` / `A summary of YYYY-MM is being written` | summary preconditions | summaries.py:81-86 |
| AI key missing message (text not read) | provider on, no ANTHROPIC_API_KEY | README; Q7 |
| `The current password is wrong` | change password | auth.py:135 |
| `This link is invalid or has expired` | set-password link used, expired or wrong | auth.py:206 |
| `That code is not right` | TOTP set-up code wrong | auth.py:298 |
| `Two-factor sign-in is already set up` / `Start set-up first` / `Set up two-factor sign-in first` | wrong order of 2FA steps | auth.py:260,294,296,350 |
| `Two-factor sign-in is for administrators` | non-admin tried set-up | auth.py:238 |
| Wrong sign-in code (`_WRONG_CODE`, text not read) | bad TOTP or recovery code | auth.py:334,355 |
| Sign-in refused, same answer as a wrong password | 5 failures per account in window | README |
| 429 + `Retry-After`: "try again in N minutes" | 20 failures per address in window | README; frontend/src/auth/messages.ts |
| `You cannot change your own roles` | Admin edits self | users.py:73 |
| `That e-mail is already in use` | duplicate user | users.py:120 |
| `You can't change this dashboard` / `You can't delete this dashboard` / `Only the owner manages a dashboard's shares` / `Copy it first: a default can't be shared` / `Only the default dashboard can be reset` / `Already shared with them` / `No such role` / `No such user` / `No such share` | dashboard rules | dashboards.py |
| 412 on dashboard save | someone saved in between; UI offers Reload | README |
| `rule N: valid_from is after valid_to` and rule-version 409 (stale `base_version`) | rules save | rules.py:120,166,195 |
| `No such rules version` | wrong ?version | rules.py:139 |
| `One or more cases do not exist` | bulk case action | cases.py:303 |
| Setting errors: `<key> must be a number`, `must be a whole number`, `has at most N decimals`, `must be from A to B`; 409/412 on stale ETag | settings page | settings_catalog.py:56-67; settings.py:89-99 |
| `from is after to` | trends range | trends.py:67 |
| 401 not signed in / 403 missing permission | session ended or role lacks the permission | auth/deps.py:62 |
| `Job not found` / `Import profile not found` | API only | jobs.py:34; imports.py:386 |

## 7. Gaps to confirm before writing

- The skill told me to read `prompts/00-project-brief.md` first. That file does not exist in the plugin folder (only SKILL.md). I proceeded without a project brief, so audience, tone, language and format are my assumptions; see questions.
- I did not read: most `frontend/src/**` components (labels, buttons), the i18n catalogue, `auth/*.py` internals, `deploy/backup.sh`, `docs/decisions/*`, the nginx config beyond one line.
- I did not run the app, so no behaviour here was observed.
