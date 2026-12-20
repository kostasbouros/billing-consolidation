# Billing Consolidation Portal: implementation plan v2

Owner: Technology & Innovation Department, Telematix Technology
Scope: G4S Mobility, Greece first, international invoices kept and tagged
Replaces: `implementation_plan v1.md` (Firebase / client-side parsing design)
Built for: VS Code with Claude Code or Copilot, one phase at a time, each phase ending in a green test run

---

## 0. What changed from v1 and why

v1 was written before any real files existed. It assumed the three sources could be compared by customer name and connection count, that no device-level or financial data would be stored, and that Firebase would hold the history. The real files rule all three out.

| v1 assumption | What the files show | v2 decision |
|---|---|---|
| Match customers by name, compare counts | 3DTracking and AX share a device key (IMEI = SERIAL). 15,782 of 17,776 invoiced IMEIs match an AX charged serial directly. Names don't line up: 68 3DT companies split across more than one AX customer and 41 AX customers cover more than one 3DT company. | Match at device level first, roll up to customer second. Customer mapping becomes a review tool, not the matching engine. |
| Strip financial columns in the browser | The reconciliation needs IMEI, SERIAL, plate, SIM and company on every row. "Consolidated billing" also needs cost (3DT) and price (AX) to value the gap in euros. | Parse server-side. Store financial columns, but show them only to roles with the `finance:view` permission. |
| Firebase Firestore + Google Sign-In | You asked for Postgres and APIs. 60,000+ rows a month with joins across three sources is relational work. | PostgreSQL 16, REST API (FastAPI), React front end. |
| Two sources (3DT, AX) | There are three. The unit listing is what tells an Active unit nobody bills from a dead SIM. | Three source types, each with many files per month. |
| One sheet per file | The AX export `12.Συμφωνίες 14-12-2026.xlsx` has two sheets, `41` and `49`, and they are **not** copies. | Import every sheet, tag it, de-duplicate on the agreement line key. See 1.2. |
| Gemini narrative and "prompt kit" | Counts must be exact and repeatable. The prompt kit existed because the work was happening in a chat window. | Dropped from the MVP. An optional AI summary can come later (Phase 8) over the stored results, behind a feature flag. |

What v1 got right and v2 keeps: the monthly run as the unit of work, persistent customer mappings and review notes, the status vocabulary for findings (`open`, `investigating`, `resolved`, `approved exception`), month-over-month trends, the 60-30-10 slate palette, tabular numerals for every count, and the rule that colour is never the only signal.

---

## 1. The source files, correlated

All three files were profiled on 20 December 2026. Counts below are from these exact files and become the first golden test set (Phase 3).

### 1.1 3DTracking invoice (`Mobility Invoice_27032.xlsx`)

What 3DTracking charges us. One row per device per service.

| Fact | Value |
|---|---|
| Sheet | one sheet, named after the billing month: `November 2026` |
| Header row | row 1 |
| Rows | 30,792 |
| Invoice number column | `Invoice` = 27032 on every row |
| Unique IMEIs | 17,776 (10 rows have a blank IMEI) |
| Companies | 3,980 |
| Services | Google 12,822 · Ultimate 11,853 · SVR 2,782 · Advanced 1,884 · Base 1,277 · Media Enabled 174 |
| Columns used | Invoice, Unit Name, IMEI, Company, Service Name, Service Cost, Cost, Hours (Month), Active Hours, % Active Time, Total Cost, Start Utc, End Utc |

More than one invoice arrives per month (the Greek invoice plus international ones). The existing script decides which invoice is "Greek" by checking whether more than half its IMEIs appear in the Greek unit listing. The portal keeps that rule but stores it as the invoice's `region`, editable by an admin, instead of re-guessing it every run.

The billing period comes from the sheet name (`November 2026` → `2026-11`). If it disagrees with the period the user picked at upload, the import stops with a warning the user must confirm.

### 1.2 ERP agreements (`12.Συμφωνίες 14-12-2026.xlsx`)

What we charge our customers in AX. One row per agreement line (device × service).

| Fact | Sheet `41` | Sheet `49` |
|---|---|---|
| Rows | 17,207 | 13,769 |
| ΧΡΕΩΣΗ / ΜΗ_ΧΡΕΩΣΗ | 17,027 / 180 | 13,466 / 303 |
| Unique SERIAL | 9,757 | 12,485 |
| Blank SERIAL | 1,186 | 753 |
| SERIALs also on the 3DT invoice | 8,998 | 11,019 |
| Typical services | ΥΠΗΡΕΣΙΑ ΕΠΟΠΤΕΙΑΣ ... (monitoring services) | ΣΥΝΔΡΟΜΗ ... (subscriptions) |
| Project groups | `01-CSB2B-41`, `01-WUMB2C-41-Ι`, ... | `01-CSSAS-49-E`, `01-WUMB2C-49-Ι`, ... |

4,218 serials appear on both sheets: the same device carries a monitoring line on `41` and a subscription line on `49`. Across both sheets there are 17,909 unique charged serials.

This breaks the current `monthly_recon.py`, which reads only the first sheet because earlier exports had copies on the later sheets. On this file it would match 8,998 invoiced devices instead of 15,782 and report roughly 6,800 false "unexplained" devices. The portal reads every sheet, records the sheet name as `ax_entity`, and de-duplicates on `(Συμφωνία, Αρ.Γρ.)`, which is unique across all 30,976 lines. If a future export again has a combined sheet plus copies, the de-duplication absorbs it.

Other things the profile turned up, each of which becomes a rule or a data-quality check:

- 1,103 ΧΡΕΩΣΗ lines have `Λήξη Υπηρεσίας` (service end) before 1 December 2026. `1900-01-01` means "no end date". A line that ended before the period starts should not count as billing the device that month.
- `Περ.Τιμ/σης` (billing frequency) is Ετήσια, Τρίμηνη, Μηνιαίο, Εξαμηνιαία, Διετία or Τριετία, and `Ημ.Τελ.Τιμ.` is the last invoice date. Together they give a "billed through" date per line, so the portal can flag lines whose next invoice is overdue. The v1 plan had no way to see this.
- 10 serials are charged to more than one AX billing customer.
- `Κωδ.Πελ.` equals `Κωδ.Πελ.Τιμ.` on every row in this file; keep both columns, since they can diverge for sub-accounts.
- The file has two columns both called `Περιγραφή` (vehicle description and service description). The importer maps them by position, not name.
- The file carries `email`, `email2`, phone-number SIMs and 8,959 lines for private individuals (`Γραμμή επιχ/σης` = ΙΔΙΩΤΗΣ). `email` and `email2` are not needed for reconciliation and are dropped at import.

Columns kept: Κωδ Σύμβασης, Ομάδα Έργου, Έργο Κωδικός, Έργο Όνομα, Κωδ.Πελ., Κωδ.Πελ.Τιμ., Πελάτης Τιμολόγησης, Συμφωνία, Αρ.Γρ., Job Number, Περιγραφή (1), Αριθμός οχήματος, SERIAL, SIM, Πάροχος Δικτύου, Υπηρεσία, Περιγραφή (2), Ιδιότητα Γρ., Ποσότητα, Τιμή, Έκπτωση Fix, Σύνολο, Περ.Τιμ/σης, Κωδ.Τελ.Τιμ., Ημ.Τελ.Τιμ., Διακοπή, Αναβλήθηκε, Έναρξη Υπηρεσίας, Λήξη Υπηρεσίας, Διευθυντής, STATUS, Γραμμή επιχ/σης, PRODUCT, Trans Type.

### 1.3 Unit listing (`Mobility Units - 26_11_2026.xlsx`)

What is live on the 3DTracking platform. One row per unit.

| Fact | Value |
|---|---|
| Header row | row 4 (rows 1 to 3 are a title, a time zone and a blank row) |
| Snapshot time | in the title: `Unit Listing Report as at 26/11/2026 11:02`, time zone GMT+02:00 |
| Rows | 24,700 |
| Unique Identifiers | 24,596 (104 duplicates) |
| Status | Active 16,859 · Inactive 7,841 |
| Product Type | values have a leading space (`" SFM"`); trim on import |
| Columns used | Company, Unit Name, Unit Group, Identifier, Last data received, Unit SIM, Last Data Elapsed, Tags, Product Type, Make, Product Info, Status, Created Date, Unit Model, Date Allocated |

`Last Data Elapsed` is text (`595 days ago`); store the parsed number of days. 57 devices have a different company name in the unit listing than on the invoice; show both, and treat the invoice company as authoritative for billing.

### 1.4 How the three connect

```text
 3DT invoice line                  AX agreement line                    Unit listing row
 ───────────────                   ─────────────────                    ────────────────
 IMEI  ─────────── device key ───  SERIAL  ──────────── device key ───  Identifier
 Unit Name  ─────── vehicle key ── Αριθμός οχήματος  ── vehicle key ──  Unit Name
 Company  ──────── customer map ── Κωδ.Πελ.Τιμ. / Πελάτης Τιμολόγησης    Company
 Service Name                      Υπηρεσία, PRODUCT                    Product Type, Product Info
 Cost (what we pay)                Τιμή, Σύνολο (what we charge)        Status, Last Data Elapsed
```

Device key normalisation: trim, upper-case, remove all whitespace. Vehicle key normalisation: upper-case, map Greek letters that look Latin (Α Β Ε Ζ Η Ι Κ Μ Ν Ο Ρ Τ Υ Χ) to Latin, strip everything except letters and digits, require at least 5 characters, and on the 3DT side also try the name with bracketed text removed. These are the rules already proven in `monthly_recon.py`.

Overlap in this file set:

| Pair | Unique devices in common |
|---|---|
| Invoice ∩ AX charged | 15,782 |
| Invoice ∩ unit listing | 17,738 |
| AX charged ∩ unit listing | 16,089 |
| All three | 15,782 |

---

## 2. Reconciliation logic (the engine)

The engine is a port of `monthly_recon.py` into a tested Python package with the business rules moved from code and text files into the database. Every run records the rule-set version it used, so a past month can be re-run and explained.

Per device, for one period:

1. Build the 3DT side: unique normalised IMEIs across all invoices in the period, minus disregarded companies (`G4S`, `G4S DEMO COMPANY`).
2. Build the AX side: unique normalised SERIALs with at least one ΧΡΕΩΣΗ line that is active in the period (service end is `1900-01-01` or on/after the period start). Lines with `Διακοπή` or `Αναβλήθηκε` set are reported separately.
3. Join on the device key: `matched`, `3dt_only`, `ax_only`.
4. Apply the classification rules in order to `3dt_only`: invoiced through routes, template, standby (reseller stock), invoiced once. Rules are regex patterns on the 3DT company, with `valid_from` and `valid_to` periods.
5. Second review by vehicle key: a `3dt_only` device whose vehicle matches an AX vehicle becomes `matched_by_vehicle` (with the reason: swapped device, other serial, AX line without serial). An `ax_only` device whose vehicle matches a `3dt_only` device becomes `matched_by_vehicle` too.
6. What is left of `3dt_only` is `unexplained`, split by "company not billed in AX at all" vs "company in AX, this device missing", and by unit status (Active, Inactive, not in listing).
7. Active-units check: every Active unit in the listing that is neither on a 3DT invoice nor charged in AX is classified (covered by a rule, vehicle billed elsewhere, AX line not charged, not invoiced anywhere).
8. Roll up to customer: each device gets a canonical customer from the AX billing code; 3DT-only devices inherit the AX customer their company most often maps to; the rest fall back to the 3DT company.
9. Value the gap (finance permission only): 3DT cost of unexplained devices is "cost with no revenue"; AX monthly-equivalent price of `ax_only` devices is "revenue with no supplier cost".
10. Billing currency check: flag ΧΡΕΩΣΗ lines whose last invoice date plus billing frequency is before the period end ("invoice overdue").

Integrity checks run at the end of every reconciliation and block publishing if they fail: matched + every category = 3DT invoiced devices; customer roll-up sums to device totals; no device appears in two categories.

---

## 3. Architecture

```text
┌──────────────────────────── Browser ─────────────────────────────┐
│ React 18 + TypeScript + Vite                                      │
│ TanStack Router · TanStack Query · TanStack Table · shadcn/ui     │
│ Tailwind · ECharts · react-dropzone · generated OpenAPI client    │
└───────────────┬───────────────────────────────────────────────────┘
                │ HTTPS, JSON, httpOnly session cookie, CSRF token
┌───────────────▼───────────────────────────────────────────────────┐
│ API: FastAPI (Python 3.12)                                         │
│ /api/v1/...  · Pydantic v2 schemas · OpenAPI 3.1 at /api/docs      │
│ Auth + RBAC · audit middleware · rate limits · structured logs     │
├────────────────────────────────────────────────────────────────────┤
│ Worker: Procrastinate (Postgres-backed job queue, no Redis)        │
│ import jobs · reconciliation runs · Excel/CSV export jobs          │
│ Parsing: python-calamine (fast) with openpyxl fallback · pandas    │
└───────────────┬───────────────────────────────────────────────────┘
                │ SQLAlchemy 2 (async) · Alembic migrations
┌───────────────▼───────────────────────────────────────────────────┐
│ PostgreSQL 16                                                      │
│ schemas: core, staging, recon, audit                               │
└────────────────────────────────────────────────────────────────────┘
 File store: local volume or S3-compatible bucket, original uploads kept read-only
```

Why Python for the API: the reconciliation logic already exists in pandas and is proven against November 2026. Porting it to TypeScript would mean re-validating every rule. FastAPI gives typed request and response models and an OpenAPI document that the front end turns into a typed client, so the two halves can't drift.

Why a Postgres job queue: an import of the AX file takes several seconds and the full reconciliation tens of seconds. Requests must not block on that. Procrastinate runs jobs from a Postgres table, so the only infrastructure is Postgres itself.

All database access goes through the API. The front end never talks to Postgres, and no other tool writes to it. Reporting tools (Power BI, Excel) get a read-only role on a `reporting` schema of views, if wanted later.

---

## 4. Data model (PostgreSQL)

Names in English, Greek source headers stored in the column-mapping profiles. All tables have `id` (bigint identity or UUID), `created_at`, `updated_at`; all imported rows keep `batch_id` and `source_row` so any number on screen can be traced back to a cell in an uploaded file.

### 4.1 `core` schema: identity, reference data, rules

| Table | Purpose and key columns |
|---|---|
| `app_user` | email (unique), display_name, password_hash (argon2id) or `sso_subject`, is_active, last_login_at, mfa_secret (optional) |
| `role`, `permission`, `role_permission`, `user_role` | RBAC (see 6.4) |
| `period` | `period` (date, first of month, unique), status `open` / `in_review` / `locked`, locked_by, locked_at |
| `customer` | canonical customer: ax_billing_code (unique, nullable), name, segment (`Γραμμή επιχ/σης`), is_internal, notes |
| `customer_alias` | source (`3dt` / `ax` / `units`), raw_name, normalised_key, customer_id, match_type (`auto_device`, `manual`, `suggested`), confirmed_by |
| `rule_set`, `rule` | versioned classification rules: category (`routes`, `template`, `standby`, `once`, `disregard`), pattern (regex), field (`3dt_company`), valid_from, valid_to, note. Replaces `invoiced_through_routes.txt`, `invoiced_once.txt` and the `STBY_PAT` line. |
| `import_profile` | per source type: header-row detection, column aliases (Greek and English), required columns, columns to drop, period extraction rule, sheet policy |
| `invoice_region` | 3DT invoice number → region (`GR`, `INTL`), set automatically on first import, editable |
| `setting` | key/value for thresholds (overdue grace days, silent-unit days = 90, match % alert) |

### 4.2 `staging` schema: one row per source line, never edited

| Table | Key columns |
|---|---|
| `import_batch` | source_type (`td_invoice`, `ax_agreements`, `unit_listing`), period, original_filename, sha256 (unique per source_type), size, sheet_names, header_row, detected_period, snapshot_at, row_count, rejected_count, status (`uploaded`, `validating`, `needs_review`, `ready`, `failed`, `superseded`), uploaded_by, superseded_by |
| `import_issue` | batch_id, severity (`error`, `warning`, `info`), sheet, row, column, code, message |
| `td_invoice_line` | batch_id, source_row, invoice_no, period, unit_name, imei_raw, device_key, company, company_units, service_name, service_cost, address_cost, cost, hours_month, active_hours, active_pct, total_cost, start_utc, end_utc |
| `ax_agreement_line` | batch_id, source_row, ax_entity (sheet name), contract_code, project_group, project_code, project_name, customer_code, billing_customer_code, billing_customer_name, agreement_no, line_no, job_number, job_start, vehicle_desc, vehicle_plate, vehicle_key, serial_raw, device_key, sim, network, service_code, service_desc, charge_type (`ΧΡΕΩΣΗ`/`ΜΗ_ΧΡΕΩΣΗ`), quantity, unit_price, discount, line_total, billing_frequency, last_invoice_code, last_invoice_date, stopped, postponed, service_start, service_end (NULL when `1900-01-01`), manager, status_code, business_line, product, trans_type. Unique `(batch_id, agreement_no, line_no)`. |
| `unit_snapshot_row` | batch_id, source_row, snapshot_at, company, unit_name, unit_group, identifier_raw, device_key, vehicle_key, last_data_received, last_data_days, unit_sim, tags, product_type, make, product_info, status, created_date, unit_model, date_allocated, tracker_type |

Indexes: `device_key` and `vehicle_key` on all three line tables, `(period, source_type, status)` on `import_batch`.

### 4.3 `recon` schema: results

| Table | Key columns |
|---|---|
| `recon_run` | period, status (`queued`, `running`, `succeeded`, `failed`, `published`), td_batch_ids[], ax_batch_ids[], unit_batch_id, rule_set_version, engine_version, started_by, started_at, finished_at, totals (jsonb), integrity_ok |
| `device_result` | run_id, device_key, td_company, td_unit_name, td_services, td_invoice_no, td_region, td_cost, ax_billing_customer_code, ax_vehicle, ax_entities[], ax_products[], ax_monthly_value, unit_status, last_data_days, product_info, unit_model, sim, created_date, outcome (`matched_id`, `matched_vehicle`, `routes`, `template`, `standby`, `once`, `unexplained`, `ax_only`), review_reason, unexplained_group, probable_swap, customer_id |
| `customer_result` | run_id, customer_id, ax_devices, td_devices, one count column per outcome, gap (3dt_only − ax_only), flag, td_cost_unexplained, ax_value_without_supplier |
| `active_unit_finding` | run_id, device_key, company, unit_name, product_type, finding |
| `billing_overdue_line` | run_id, ax line id, billed_through, days_overdue |
| `period_kpi` | one row per published run: everything currently in `dash_history.csv`, plus match %, € figures. Feeds the trend charts. |

### 4.4 Review workflow (outlives runs)

| Table | Key columns |
|---|---|
| `case` | subject_type (`device`, `customer`), subject_key, opened_in_period, state (`open`, `investigating`, `resolved`, `approved_exception`), assignee_id, due_date, resolution_code |
| `case_note` | case_id, author_id, body, created_at |
| `case_event` | case_id, from_state, to_state, actor_id, at |

A case is keyed by device or customer, not by run, so a device that stays unexplained for three months carries one case with its history. New runs link to open cases automatically.

### 4.5 `audit` schema

`audit_log`: actor_id, action, entity, entity_id, before (jsonb), after (jsonb), ip, user_agent, at. Written by API middleware for every create, update, delete, login, export and permission change. Append-only (no UPDATE/DELETE grant for the app role).

---

## 5. Import pipeline

Each uploaded file is its own `import_batch`. A period can hold any number of batches per source type; the run uses every `ready` batch for the period (for unit listings: the one whose snapshot is closest after the period end, overridable).

1. **Upload.** Drag several files at once, any mix of types. Files stream to the file store (limit 50 MB each, `.xlsx`, `.xls`, `.csv`). SHA-256 computed; an identical file already imported is refused with a link to the earlier batch.
2. **Detect.** Source type from headers (the profile's required columns), not from the file name. Header row found by scanning the first 20 rows for the best match to the profile (finds row 4 in the unit listing). Period from the sheet name (invoice), from the AX file name date or upload period (agreements), from the title line (unit listing).
3. **Parse** in the worker with python-calamine. Every sheet that matches the profile is read; AX sheet names become `ax_entity`.
4. **Validate** and write `import_issue` rows. Errors stop the batch: missing required column, period mismatch not confirmed, zero rows. Warnings let it continue: blank IMEI/SERIAL, duplicate Identifier in the listing, `1900-01-01` dates, serial charged to more than one AX customer, unknown service names, company name differs between listing and invoice.
5. **Load** into the staging table with `COPY` (fast; 30,000 rows in under a second).
6. **Preview** for the user: rows read, rows rejected, unique devices, per-sheet counts, top warnings, and a diff against the same source in the previous period (new devices, removed devices, new companies).
7. **Confirm.** Batch becomes `ready`. Replacing a file supersedes the old batch; nothing is deleted, so earlier runs stay reproducible.

A period can be re-run as often as needed until it is locked. Locking freezes its batches and its published run.

---

## 6. API (REST, `/api/v1`)

Conventions: JSON, snake_case, cursor pagination (`?cursor=&limit=`), filtering via query params, sorting via `?sort=-gap`, errors as RFC 9457 problem+json, `ETag` / `If-Match` on edits to rules, mappings and cases, idempotency key header on uploads and run starts. Long operations return `202 Accepted` with a job resource to poll.

### 6.1 Auth and users

| Method and path | Purpose |
|---|---|
| `POST /auth/login`, `POST /auth/logout`, `POST /auth/refresh` | session cookie login |
| `GET /auth/me` | current user, roles, permissions |
| `POST /auth/password/forgot`, `POST /auth/password/reset` | reset by emailed token |
| `GET/POST /users`, `GET/PATCH/DELETE /users/{id}` | user management (admin) |
| `POST /users/{id}/roles`, `DELETE /users/{id}/roles/{role}` | role assignment |
| `GET /roles`, `GET /permissions` | read the RBAC catalogue |

### 6.2 Imports and periods

| Method and path | Purpose |
|---|---|
| `GET /periods`, `POST /periods`, `PATCH /periods/{period}` | list, open, change status (lock/unlock with reason) |
| `POST /imports` (multipart, many files) | upload, returns batch ids |
| `GET /imports?period=&source_type=&status=` | import history |
| `GET /imports/{id}`, `GET /imports/{id}/issues`, `GET /imports/{id}/preview` | detail, issues, preview and diff |
| `POST /imports/{id}/confirm`, `POST /imports/{id}/supersede` | accept, replace |
| `GET /imports/{id}/download` | original file (permission `imports:download`) |
| `GET/PUT /import-profiles/{source_type}` | column aliases and detection rules |

### 6.3 Reconciliation, results, cases

| Method and path | Purpose |
|---|---|
| `POST /runs` `{period}` | start a run, returns job |
| `GET /runs?period=`, `GET /runs/{id}` | list, status, totals, integrity result |
| `POST /runs/{id}/publish` | make it the period's official run |
| `GET /runs/{id}/kpis` | headline numbers |
| `GET /runs/{id}/devices` | filterable device results (outcome, company, customer, product, unit status, region, swap) |
| `GET /runs/{id}/customers` | customer roll-up |
| `GET /runs/{id}/products`, `/services`, `/unexplained`, `/active-findings`, `/overdue` | breakdowns |
| `GET /runs/{id}/compare/{other_run_id}` | device and customer movement between two runs |
| `POST /runs/{id}/exports` `{format: xlsx|csv, view}` | export job; `xlsx` reproduces today's `Reconciliation_YYYY-MM_Greece.xlsx` sheets |
| `GET /trends?from=&to=` | `period_kpi` series |
| `GET/POST /cases`, `PATCH /cases/{id}`, `POST /cases/{id}/notes`, `POST /cases/bulk` | review workflow |
| `GET /devices/{device_key}/history` | one device across every period and source |

### 6.4 Reference data and admin

| Method and path | Purpose |
|---|---|
| `GET/POST/PATCH /customers`, `POST /customers/{id}/merge` | canonical customers |
| `GET /customer-aliases?unmapped=true`, `POST /customer-aliases/bulk` | mapping queue |
| `GET/POST/PATCH/DELETE /rules`, `POST /rules/preview` | rule editing; preview returns which devices would move and the new headline numbers before saving (this is Prompt 4 from the handoff pack, done properly) |
| `GET/PATCH /settings` | thresholds |
| `GET /audit-log` | filterable audit trail |
| `GET /health`, `GET /health/ready` | liveness and DB/queue readiness |
| `GET /jobs/{id}` | background job status |

### 6.5 Roles

| Role | Can |
|---|---|
| Administrator | everything, including users, roles, settings, profiles, unlock periods |
| Billing manager | upload, confirm, run, publish, lock periods, edit rules and mappings, see finance figures, export |
| Analyst | upload, run, work cases, edit mappings, export; no finance figures, no rules, no publish |
| Viewer | read dashboards and published runs |
| Auditor | read everything including the audit log; change nothing |

Permissions are fine-grained (`imports:create`, `runs:publish`, `rules:edit`, `finance:view`, `users:manage`, `audit:read`, ...) so roles can be adjusted without code changes. The API checks permissions on every endpoint; the UI only hides what the user can't use.

---

## 7. Front end

### 7.1 Navigation

Left sidebar, 252 px, collapsible: **Dashboard**, **Reconciliation**, **Customers**, **Devices**, **Cases**, **Trends**, then a divider and **Imports**, **Rules & mappings**, **Administration** (Users, Roles, Import profiles, Settings, Audit log, System). Top bar: period picker (defaults to the latest published period), global search by IMEI, plate, SIM or customer, user menu.

### 7.2 Dashboard (landing page)

Answers "how did this month land, and what do I chase first" in one screen.

1. KPI row: 3DT invoiced devices · matched (count and %, with change vs last month) · unexplained · AX only · active units not billed by anyone. With `finance:view`: monthly 3DT cost of unexplained devices and AX value with no supplier cost.
2. "Where the invoice lands": one horizontal stacked bar, matched by ID, matched by vehicle, routes, once, standby, templates, unexplained. Each segment clickable to the filtered device list.
3. Twelve-month trend: match % line plus 3DT-only and AX-only bars.
4. Top 10 customers by gap, with case state.
5. Unexplained breakdown (company in AX or not × Active / Inactive / not listed) as a small matrix.
6. Import status strip for the period: which source types have ready files, which have warnings, last run time and whether it is published.

### 7.3 Other screens

- **Reconciliation**: tabs for the run's breakdowns (Products, Services, Unexplained, Active-units check, Overdue billing, Probable swaps). Each table sortable, filterable, exportable.
- **Customers**: customer roll-up grid; a side drawer shows aliases on each side, device list, 6-month sparkline, open cases, notes.
- **Devices**: full device grid with saved filters; device drawer shows the device in all three sources side by side and its history across periods.
- **Cases**: queue grouped by state and assignee, bulk assign, bulk resolve with a reason code.
- **Trends**: everything in `period_kpi` over time, plus a period-to-period comparison (new unexplained companies, resolved ones).
- **Imports**: upload page (multi-file dropzone, auto-detected type per file, per-file progress, preview and confirm) and import history with issues.
- **Rules & mappings**: rule list with preview-before-save; unmapped-customer queue with suggestions ranked by device overlap first, name similarity (pg_trgm) second.
- **Administration**: users (invite, deactivate, reset password, assign roles), roles and permissions matrix, import profiles, settings, audit log viewer, system health (DB size, queue depth, failed jobs).

### 7.4 Visual design

Keep v1's palette and typography (slate neutrals, cobalt `#1D4ED8` accent, green / amber / crimson / slate status colours always with a text label; Plus Jakarta Sans, Public Sans, IBM Plex Mono with `tabular-nums`). Add:

- Greek and English UI strings from day one (i18next), Greek source headers shown as-is in import screens.
- Dates in `dd/MM/yyyy`, times in Europe/Athens, numbers in `el-GR` format for euro values.
- Dark mode via CSS variables.
- Keyboard: `/` focuses search, `j`/`k` move through grid rows, `Esc` closes drawers.
- Grids virtualised (TanStack Virtual) so 18,000-row device lists scroll without paging; server-side filtering and sorting.
- WCAG 2.1 AA contrast on every status colour; check with axe in CI.

---

## 8. Security and data protection

The data includes IMEIs, SIM phone numbers, vehicle plates and the names of private individuals, so it is personal data under GDPR.

- Data minimisation: drop `email`, `email2`, `Υπόλοιπο Πελάτη` (customer balance), and the AX staff columns other than `Διευθυντής` at import.
- Passwords with argon2id; optional TOTP MFA, required for Administrator. Microsoft Entra ID (OIDC) single sign-on as a Phase 7 option if the department uses Microsoft 365.
- Sessions in httpOnly, Secure, SameSite=Lax cookies; CSRF token on writes; login rate-limited and locked after repeated failures.
- Postgres roles: `app_rw` (no DDL, no access to `audit` updates), `app_migrate` (DDL, used only by Alembic), `reporting_ro`.
- Uploaded files stored read-only, encrypted at rest on the volume or bucket, retained per a configurable policy (default 24 months), deletion logged.
- Every export logged in the audit trail with the filters used.
- Secrets in environment variables loaded from `.env` locally and from the host's secret store in production; `.env` is in `.gitignore`.

---

## 9. Repository layout for VS Code

```text
billing-portal/
├── .devcontainer/            devcontainer.json, docker-compose.dev.yml
├── .vscode/                  extensions.json, launch.json, settings.json, tasks.json
├── .github/workflows/        ci.yml
├── CLAUDE.md                 project rules for Claude Code (see 9.3)
├── docker-compose.yml        postgres, api, worker, web, (optional) minio
├── .env.example
├── backend/
│   ├── pyproject.toml        uv-managed; fastapi, sqlalchemy[asyncio], asyncpg, alembic,
│   │                         pydantic-settings, procrastinate, python-calamine, openpyxl,
│   │                         pandas, argon2-cffi, pyotp, structlog, pytest, pytest-asyncio,
│   │                         httpx, testcontainers, ruff, mypy
│   ├── alembic/              migrations
│   ├── app/
│   │   ├── main.py           FastAPI app, routers, middleware
│   │   ├── config.py
│   │   ├── db/               engine, session, models (one module per schema)
│   │   ├── auth/             login, sessions, RBAC dependency, MFA
│   │   ├── api/v1/           routers: auth, users, periods, imports, runs, results,
│   │   │                     cases, customers, rules, settings, audit, health
│   │   ├── schemas/          Pydantic request/response models
│   │   ├── imports/          profiles, detection, parsers (td_invoice, ax_agreements,
│   │   │                     unit_listing), validators, loader (COPY)
│   │   ├── recon/            engine package: normalise.py, classify.py, vehicle.py,
│   │   │                     rollup.py, active_units.py, billing_currency.py,
│   │   │                     integrity.py, run.py
│   │   ├── exports/          xlsx and csv writers
│   │   ├── jobs/             procrastinate tasks
│   │   └── audit/
│   └── tests/
│       ├── fixtures/         small anonymised samples of each source (see Phase 1)
│       ├── golden/           expected totals for the full November 2026 set
│       ├── unit/ and api/
└── frontend/
    ├── package.json          react, @tanstack/react-router, @tanstack/react-query,
    │                         @tanstack/react-table, @tanstack/react-virtual, tailwindcss,
    │                         shadcn/ui, echarts-for-react, react-dropzone, i18next,
    │                         zod, react-hook-form, openapi-typescript, openapi-fetch,
    │                         vitest, @testing-library/react, playwright, @axe-core/playwright
    └── src/
        ├── api/              generated client (npm run gen:api)
        ├── routes/           dashboard, reconciliation, customers, devices, cases,
        │                     trends, imports, rules, admin/*
        ├── components/       kpi-card, stacked-outcome-bar, data-grid, drawer, ...
        ├── i18n/el.json, en.json
        └── theme/
```

### 9.1 VS Code setup

`.vscode/extensions.json` recommends: ms-python.python, charliermarsh.ruff, ms-python.mypy-type-checker, dbaeumer.vscode-eslint, esbenp.prettier-vscode, bradlc.vscode-tailwindcss, ms-azuretools.vscode-docker, ms-vscode-remote.remote-containers, mtxr.sqltools with the PostgreSQL driver, humao.rest-client, anthropic.claude-code.

`launch.json` has three configurations: API (uvicorn with reload, debugpy), worker, and front end (Vite + Chrome debugger), plus a compound "Full stack".

`tasks.json`: `db:up`, `db:migrate`, `db:seed`, `api:test`, `web:test`, `gen:api`, `e2e`.

Open the folder in the dev container ("Reopen in Container") and everything, including Postgres, runs without installing anything on Windows apart from Docker Desktop and VS Code.

### 9.2 CI

GitHub Actions on every push: ruff, mypy, pytest against a Postgres service container, front-end lint, type-check, vitest, Playwright smoke test against `docker compose up`, axe accessibility check on the dashboard. Migrations are tested by upgrading an empty database and downgrading one step.

### 9.3 `CLAUDE.md` starter

```markdown
# Billing Consolidation Portal

- Read docs/implementation_plan_v2.md before starting a phase. Work one phase at a time.
- Device key: trim, upper-case, remove whitespace. Never match on anything else first.
- The reconciliation engine (backend/app/recon) is pure Python with no DB or HTTP imports.
  It takes DataFrames and a rule set and returns DataFrames. Test it without Postgres.
- Every change to recon must keep tests/golden passing. If a golden number changes on
  purpose, update the expected file in the same commit and say why in the message.
- All DB access goes through SQLAlchemy in backend/app/db. No raw SQL in routers.
- Every endpoint declares its permission with Depends(require("...")).
- Never log IMEIs, SIMs, plates or customer names at INFO level.
- Front end calls the API only through src/api (generated). Run `npm run gen:api` after
  changing a schema.
- Real source files never go in the repo. Fixtures are anonymised.
```

---

## 10. Delivery phases

Each phase ends with its acceptance check passing. Estimates assume one developer working with Claude Code.

| Phase | Deliverable | Acceptance check | Estimate |
|---|---|---|---|
| 0. Skeleton | Repo, dev container, Docker Compose (Postgres 16, API, worker, web), CI, `/health`, empty React shell with sidebar | `docker compose up` gives a page at :5173 and a green `/api/v1/health/ready` | 2 days |
| 1. Schema and fixtures | Alembic migrations for all schemas in section 4; seed roles, permissions, admin user, rules from the two `.txt` files and `STBY_PAT`; anonymised fixtures (200 devices across all three sources, built from the real files with IMEIs and names replaced) | Migrations up and down cleanly; seed is idempotent | 3 days |
| 2. Import pipeline | Profiles, detection, three parsers, validators, COPY loader, batch lifecycle, import APIs | The three uploaded files import with the counts in section 1 (30,792 / 30,976 across 2 sheets / 24,700 rows); re-uploading a file is refused; a renamed column produces a clear error | 5 days |
| 3. Engine | `recon` package ported from `monthly_recon.py` with all sheets read, service-end filter, billing-currency check, integrity checks; golden test on the full file set | Golden totals reproduced; integrity checks pass; the first-sheet-only behaviour is covered by a regression test that fails if reintroduced | 6 days |
| 4. Runs and results API | Run job, publish, all result endpoints, exports (xlsx matching today's workbook sheets, csv), trends, compare | Export of a run opens in Excel with the same sheets as `Reconciliation_2026-11_Greece.xlsx` | 4 days |
| 5. Auth and admin | Login, sessions, RBAC, users and roles screens, audit log and viewer, settings, password reset | Permission matrix test: every endpoint × every role returns the expected 2xx/403 | 4 days |
| 6. Dashboard and analysis UI | Dashboard, Reconciliation, Customers, Devices, Trends, Imports screens; i18n el/en | Playwright: upload three fixture files, confirm, run, publish, see KPIs; axe has no serious violations | 8 days |
| 7. Review workflow and rules UI | Cases, notes, bulk actions, rule editor with preview, mapping queue, optional Entra ID SSO, TOTP | A device left unexplained across two runs keeps one case with both periods in its history | 5 days |
| 8. Hardening and go-live | Backups (pg_dump nightly + WAL archiving), restore drill, retention job, load test with 12 months of data, deployment guide, user guide | Restore from backup into a clean host reproduces the last published run's totals | 3 days |
| 9. Optional | AI monthly summary over `period_kpi` and top cases (provider-agnostic, off by default); Power BI reporting views; scheduled import from a shared folder | Decided after go-live | |

Total for phases 0 to 8: about 40 working days.

### 10.1 Migration of history

Import `dash_history.csv` into `period_kpi` so the trend chart starts with November 2026. Earlier device-level history does not exist and is not reconstructed.

---

## 11. Decisions that need your call

These are set to the recommended option in this plan. Change any of them before Phase 2 starts.

1. **Financial data.** Recommended: store cost and price, show them only with `finance:view`. Alternative: keep v1's zero-financial rule, which removes the euro figures from the dashboard.
2. **AX lines with an end date before the period.** Recommended: they no longer count as billing the device. Alternative: count every ΧΡΕΩΣΗ line regardless of dates (the current script's behaviour), which hides about 1,100 lines that may have stopped billing.
3. **Units under the company `G4S`.** 101 Active units were excluded from the active-units check last month because `G4S` is disregarded. Recommended: keep disregarding them on the invoice side but report them on the active-units check as their own category.
4. **Hosting.** Recommended: a company Linux VM or Azure with Docker Compose and a managed Postgres. The portal does not need to run on the Windows desktop that holds the `Billing Dashboard` folder today.
5. **Sign-in.** Recommended: local accounts with MFA at go-live, Entra ID SSO once IT registers the app.

---

## 12. Open data questions

- The November invoice total was quoted as 17,796 earlier; the file has 17,776 unique IMEIs plus 10 rows with a blank IMEI. The import preview will show both numbers so the source of the difference can be confirmed with 3DTracking.
- Are sheets `41` and `49` two AX legal entities or two business lines? The plan treats them as `ax_entity` either way; the dashboard label should use the right name.
- Is the AX export always taken mid-month (this one is dated 14 December for the November invoice)? If yes, the "active in period" rule should use the period end, not the export date, which is what this plan does.
