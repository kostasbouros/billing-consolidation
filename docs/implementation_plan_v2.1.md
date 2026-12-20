# Billing Consolidation Portal: implementation plan v2.1

Owner: Technology & Innovation Department, Telematix Technology
Scope: G4S Mobility, Greece first, international invoices kept and tagged
Replaces: `implementation_plan_v2.md` (kept unchanged next to this file)
Built for: VS Code with Claude Code, one phase at a time, each phase ending in a green test run

---

## v2.1 changes (20 December 2026)

v2.1 is v2 after a review and a requirements interview. Each change below is also applied in the section it names. Items marked **OPEN** need the owner's answer before the phase that depends on them.

| # | Change | Where |
|---|---|---|
| 1 | No euro figures before Phase 9. `Cost`, `Service Cost`, `Total Cost`, `Τιμή`, `Έκπτωση Fix` and `Σύνολο` are not imported. `finance:view`, euro KPIs and gap valuation move to Phase 9. | 1.1, 1.2, 2, 4, 6, 7, 10, 11 |
| 2 | An AX ΧΡΕΩΣΗ line that ended before the period is not counted as billing, and gets its own outcome `ended_line_still_invoiced`. | 2, 4.3, 11 |
| 3 | `G4S` units are reported in the active-units check as their own category. | 2, 11 |
| 4 | Sheets `41` and `49` are business lines: 41 = monitoring, 49 = subscriptions. Labels live in `import_profile`, so a new sheet needs no code change. | 1.2, 4.1 |
| 5 | Sign-in: local accounts without MFA at go-live (owner's choice). **OPEN:** TOTP for Administrator is recommended; if refused, record the risk in an ADR. | 8, 11 |
| 6 | Users build their own dashboards from a widget catalogue, share them and copy shared ones. The 7.2 layout becomes the default. | 4.1, 6.6, 7.2, 10 |
| 7 | The source counts in section 1 did not add up in three places. Derived again with one normalisation on 20 Dec 2026 (owner); the golden values and their method are in `backend/tests/fixtures/EXPECTED.md`. | 1.2, 1.3, 1.4, 12 |
| 8 | The unit listing used is the latest snapshot on or before the 3DT invoice date (v2 said "closest after the period end", which no file meets). | 5 |
| 9 | The AX period comes from the period chosen at upload; the date in the file name only raises a warning. | 5 |
| 10 | "Active in period" is defined once (section 2, step 2). | 2, 12 |
| 11 | AX de-duplication happens before loading; the unique constraint is kept. | 1.2, 5 |
| 12 | Golden tests run on an anonymised set in CI and on the real files only locally. Expected values are worked out by hand, never copied from `monthly_recon.py`. | 3 (testing), 10 |
| 13 | Login and a permission check exist from Phase 0, so every endpoint can declare its permission from the start. | 10 |
| 14 | Engine first: the pure-Python engine and parsers are built and proven on files before the database and API. | 10 |
| 15 | Python 3.13 everywhere (CI, dev container, local virtual environment). | 3, 9 |
| 16 | Dependencies are approved phase by phase, with the person who maintains each one and why the standard library won't do. CI adds a dependency vulnerability scan. | 9, 9.2 |
| 17 | Retention of 24 months covers database rows as well as uploaded files. **OPEN:** the legal basis and the approver for hosting personal data. | 8 |
| 18 | Hosting: **OPEN**. Until an approved host exists, development uses anonymised fixtures only, and real files stay on the owner's machine in `data/` (git-ignored, unreadable by Claude). | 8, 11 |
| 19 | "Slower than Excel" is grounds to reject the portal. Targets: import of the three files under 60 s, a run under 2 min, device grid scroll without paging. **OPEN:** confirm the numbers. | 10 |
| 20 | The table `case` is renamed `review_case`, because `CASE` is an SQL keyword. | 4.4 |

---

## 0. What changed from v1 and why

v1 was written before any real files existed. It assumed the three sources could be compared by customer name and connection count, that no device-level or financial data would be stored, and that Firebase would hold the history. The real files rule all three out.

| v1 assumption | What the files show | v2 decision |
|---|---|---|
| Match customers by name, compare counts | 3DTracking and AX share a device key (IMEI = SERIAL). 15,782 of 17,776 invoiced IMEIs match an AX charged serial directly. Names don't line up: 68 3DT companies split across more than one AX customer and 41 AX customers cover more than one 3DT company. | Match at device level first, roll up to customer second. Customer mapping becomes a review tool, not the matching engine. |
| Strip financial columns in the browser | The reconciliation needs IMEI, SERIAL, plate, SIM and company on every row. "Consolidated billing" also needs cost (3DT) and price (AX) to value the gap in euros. | Parse server-side. Store financial columns, but show them only to roles with the `finance:view` permission. *(v2.1: deferred to Phase 9; see change 1.)* |
| Firebase Firestore + Google Sign-In | You asked for Postgres and APIs. 60,000+ rows a month with joins across three sources is relational work. | PostgreSQL 16, REST API (FastAPI), React front end. |
| Two sources (3DT, AX) | There are three. The unit listing is what tells an Active unit nobody bills from a dead SIM. | Three source types, each with many files per month. |
| One sheet per file | The AX export `12.Συμφωνίες 14-12-2026.xlsx` has two sheets, `41` and `49`, and they are **not** copies. | Import every sheet, tag it, de-duplicate on the agreement line key. See 1.2. |
| Gemini narrative and "prompt kit" | Counts must be exact and repeatable. The prompt kit existed because the work was happening in a chat window. | Dropped from the MVP. An optional AI summary can come later (Phase 8) over the stored results, behind a feature flag. |

What v1 got right and v2 keeps: the monthly run as the unit of work, persistent customer mappings and review notes, the status vocabulary for findings (`open`, `investigating`, `resolved`, `approved exception`), month-over-month trends, the 60-30-10 slate palette, tabular numerals for every count, and the rule that colour is never the only signal.

---

## 1. The source files, correlated

All three files were profiled on 20 December 2026. Counts below are from these exact files and become the first golden test set (Phase 2 in v2.1), once derived again (change 7).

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
| Columns used | Invoice, Unit Name, IMEI, Company, Service Name, Hours (Month), Active Hours, % Active Time, Start Utc, End Utc. Not imported until Phase 9: Service Cost, Cost, Total Cost. |
| IMEI type | Read as text. Excel may store 15-digit IMEIs as numbers, which loses precision and leading zeros; the parser converts numbers without a decimal point back to digits and raises an issue for anything in scientific notation. |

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

> **Resolved (change 7, 20 Dec 2026):** 18,024 is the number of unique serials on any line; 17,909 are *charged* (at least one ΧΡΕΩΣΗ line), and 115 serials have only ΜΗ_ΧΡΕΩΣΗ lines. The "8,998 / 11,019 on the invoice" figures were not re-derived and are not golden values. All counts, with their method, are in `backend/tests/fixtures/EXPECTED.md`.

Sheet labels (owner, 20 Dec 2026): the sheets are business lines, `41` = monitoring services, `49` = subscriptions. Labels are stored in the AX `import_profile`; a sheet not in the profile imports with its raw name and a warning.

This breaks the current `monthly_recon.py`, which reads only the first sheet because earlier exports had copies on the later sheets. On this file it would match 8,998 invoiced devices instead of 15,782 and report roughly 6,800 false "unexplained" devices. The portal reads every sheet, records the sheet name as `ax_entity`, and de-duplicates on `(Συμφωνία, Αρ.Γρ.)`, which is unique across all 30,976 lines. De-duplication runs in the parser, before the `COPY`, so the unique constraint in 4.2 never fails on a copy sheet. When the same key appears on more than one sheet, the first sheet in workbook order wins. Each dropped duplicate is written to `import_issue` (code `ax_duplicate_line`, info), with its sheet and row. If the duplicate rows differ in any kept column, the issue is a warning instead.

Other things the profile turned up, each of which becomes a rule or a data-quality check:

- 1,103 lines (of any `Ιδιότητα Γρ.`) have `Λήξη Υπηρεσίας` (service end) before 1 December 2026; 888 of them are ΧΡΕΩΣΗ lines, and 881 of those ended before 1 November 2026 (re-derived, change 7). `1900-01-01` means "no end date". A line that ended before the period starts does not count as billing the device that month; see section 2, step 2.
- `Περ.Τιμ/σης` (billing frequency) is Ετήσια, Τρίμηνη, Μηνιαίο, Εξαμηνιαία, Διετία or Τριετία, and `Ημ.Τελ.Τιμ.` is the last invoice date. Together they give a "billed through" date per line, so the portal can flag lines whose next invoice is overdue. The v1 plan had no way to see this.
- 10 serials are charged to more than one AX billing customer.
- `Κωδ.Πελ.` equals `Κωδ.Πελ.Τιμ.` on every row in this file; keep both columns, since they can diverge for sub-accounts.
- The file has two columns both called `Περιγραφή` (vehicle description and service description). The importer maps them by position, not name.
- The file carries `email`, `email2`, phone-number SIMs and 8,959 lines for private individuals (`Γραμμή επιχ/σης` = ΙΔΙΩΤΗΣ). `email` and `email2` are not needed for reconciliation and are dropped at import.

Columns kept: Κωδ Σύμβασης, Ομάδα Έργου, Έργο Κωδικός, Έργο Όνομα, Κωδ.Πελ., Κωδ.Πελ.Τιμ., Πελάτης Τιμολόγησης, Συμφωνία, Αρ.Γρ., Job Number, Περιγραφή (1), Αριθμός οχήματος, SERIAL, SIM, Πάροχος Δικτύου, Υπηρεσία, Περιγραφή (2), Ιδιότητα Γρ., Ποσότητα, Περ.Τιμ/σης, Κωδ.Τελ.Τιμ., Ημ.Τελ.Τιμ., Διακοπή, Αναβλήθηκε, Έναρξη Υπηρεσίας, Λήξη Υπηρεσίας, Διευθυντής, STATUS, Γραμμή επιχ/σης, PRODUCT, Trans Type.

Not imported until Phase 9: Τιμή, Έκπτωση Fix, Σύνολο. Always dropped: email, email2, Υπόλοιπο Πελάτη, and every staff column except Διευθυντής. The import profile lists dropped columns by name. Checked against the real header row on 20 Dec 2026: `Έναρξη JN`, `Εξ.Μαζ.Συμφ.`, `Εξ.Μαζ.Έργ.`, the staff columns `Διαχειριστής`, `Υπεύθυνος`, `Εργαζόμενος` and the euro columns are dropped (`app/imports/profiles.py`). Any column that is neither kept nor dropped raises an import warning, so a new column in AX is noticed.

### 1.3 Unit listing (`Mobility Units - 26_11_2026.xlsx`)

What is live on the 3DTracking platform. One row per unit.

| Fact | Value |
|---|---|
| Header row | row 4 (rows 1 to 3 are a title, a time zone and a blank row) |
| Snapshot time | in the title: `Unit Listing Report as at 26/11/2026 11:02`, time zone GMT+02:00 |
| Rows | 24,700 |
| Unique Identifiers | 24,595, plus 55 rows with a blank Identifier; 47 Identifiers appear on more than one row (97 rows). Re-derived under change 7; v2 counted the blanks as one Identifier. |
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
 Cost (what we pay, Phase 9)       Τιμή, Σύνολο (we charge, Phase 9)    Status, Last Data Elapsed
```

Device key normalisation: trim, upper-case, remove all whitespace. Vehicle key normalisation: upper-case, map Greek letters that look Latin (Α Β Ε Ζ Η Ι Κ Μ Ν Ο Ρ Τ Υ Χ) to Latin, strip everything except letters and digits, require at least 5 characters, and on the 3DT side also try the name with bracketed text removed. These are the rules already proven in `monthly_recon.py`.

Overlap in this file set:

| Pair | Unique devices in common |
|---|---|
| Invoice ∩ AX charged | 15,782 |
| Invoice ∩ unit listing | 17,738 |
| AX charged ∩ unit listing | 16,089 |
| All three | 15,782 |

Re-derived under change 7 (20 Dec 2026): all four values hold. Also: 38 invoiced IMEIs are not in the listing, and 100 Active units are neither invoiced nor charged.

---

## 2. Reconciliation logic (the engine)

The engine is a port of `monthly_recon.py` into a tested Python package with the business rules moved from code and text files into the database. Every run records the rule-set version it used, so a past month can be re-run and explained.

Per device, for one period:

1. Build the 3DT side: unique normalised IMEIs across all invoices in the period, minus disregarded companies (`G4S`, `G4S DEMO COMPANY`).
2. Build the AX side: unique normalised SERIALs with at least one ΧΡΕΩΣΗ line that is active in the period. **Active in period** means service start is blank or on or before the period end, and service end is `1900-01-01` (no end) or on or after the period start. This is the only definition; section 12 uses the same one. Lines with `Διακοπή` or `Αναβλήθηκε` set are reported separately. A device whose only ΧΡΕΩΣΗ lines ended before the period start is not on the AX side. If it is on the 3DT invoice, its outcome is `ended_line_still_invoiced` (owner, 20 Dec 2026), so it is reported but not counted as matched.
3. Join on the device key: `matched`, `3dt_only`, `ax_only`.
4. Apply the classification rules in order to `3dt_only`: invoiced through routes, template, standby (reseller stock), invoiced once. Rules are regex patterns on the 3DT company, with `valid_from` and `valid_to` periods.
5. Second review by vehicle key: a `3dt_only` device whose vehicle matches an AX vehicle becomes `matched_by_vehicle` (with the reason: swapped device, other serial, AX line without serial). An `ax_only` device whose vehicle matches a `3dt_only` device becomes `matched_by_vehicle` too.
6. What is left of `3dt_only` is `unexplained`, split by "company not billed in AX at all" vs "company in AX, this device missing", and by unit status (Active, Inactive, not in listing).
7. Active-units check: every Active unit in the listing that is neither on a 3DT invoice nor charged in AX is classified (covered by a rule, vehicle billed elsewhere, AX line not charged, not invoiced anywhere). Units of the disregarded company `G4S` are not dropped here: they get their own category, `g4s_internal` (owner, 20 Dec 2026).
8. Roll up to customer: each device gets a canonical customer from the AX billing code; 3DT-only devices inherit the AX customer their company most often maps to; the rest fall back to the 3DT company.
9. *(Phase 9, not in the MVP)* Value the gap: the 3DT cost of unexplained devices is "cost with no revenue", and the AX monthly-equivalent price of `ax_only` devices is "revenue with no supplier cost". Needs the cost and price columns and the `finance:view` permission, both added in Phase 9.
10. Billing currency check: flag ΧΡΕΩΣΗ lines whose last invoice date plus billing frequency is before the period end ("invoice overdue").

Integrity checks run at the end of every reconciliation and block publishing if they fail: matched + every category (including `ended_line_still_invoiced`) = 3DT invoiced devices; customer roll-up sums to device totals; no device appears in two categories.

**Expected values for tests.** The engine replaces `monthly_recon.py`, which reads only the first AX sheet and so is wrong on the November file. Its output is used only for characterisation tests on older single-sheet exports, where it was right. Golden values for November 2026 are worked out independently: by hand, or with a separate, reviewed one-off query. They are never copied from the new engine's output. CI runs the golden tests on the anonymised set. The full real set runs only on the owner's machine (`pytest -m real_data`), because real files never enter the repo.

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
│ API: FastAPI (Python 3.13)                                         │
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

Why a Postgres job queue: an import of the AX file takes several seconds and the full reconciliation tens of seconds. Requests must not block on that. Procrastinate runs jobs from a Postgres table, so the only infrastructure is Postgres itself. (Dependency to approve in Phase 3. The fallback is a small `job` table polled with `SELECT ... FOR UPDATE SKIP LOCKED`.) Every job is idempotent and safe to retry. The worker finishes or releases its current job on SIGTERM and then exits.

All database access goes through the API. The front end never talks to Postgres, and no other tool writes to it. Reporting tools (Power BI, Excel) get a read-only role on a `reporting` schema of views, if wanted later.

---

## 4. Data model (PostgreSQL)

Names in English, Greek source headers stored in the column-mapping profiles. All tables have `id` (bigint identity), `created_at`, `updated_at`; all imported rows keep `batch_id` and `source_row` so any number on screen can be traced back to a cell in an uploaded file.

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
| `login_attempt` | email_hash, ip, at, succeeded. Rate limiting and lockout state lives here, because there is no Redis. |
| `dashboard` | owner_id (NULL = system default), name, layout (jsonb: widgets with type, config, x, y, w, h), schema_version, is_system_default. ETag from `updated_at`. |
| `dashboard_share` | dashboard_id, grantee_user_id or grantee_role_id (exactly one, CHECK constraint), granted_by, granted_at. Shares are view-only; to change a shared dashboard you copy it. |

### 4.2 `staging` schema: one row per source line, never edited

| Table | Key columns |
|---|---|
| `import_batch` | source_type (`td_invoice`, `ax_agreements`, `unit_listing`), period, original_filename, sha256 (unique per source_type), size, sheet_names, header_row, detected_period, snapshot_at, row_count, rejected_count, status (`uploaded`, `validating`, `needs_review`, `ready`, `failed`, `superseded`), uploaded_by, superseded_by |
| `import_issue` | batch_id, severity (`error`, `warning`, `info`), sheet, row, column, code, message |
| `td_invoice_line` | batch_id, source_row, invoice_no, period, unit_name, imei_raw, device_key, company, company_units, service_name, hours_month, active_hours, active_pct, start_utc, end_utc (service_cost, address_cost, cost, total_cost are added by a Phase 9 migration) |
| `ax_agreement_line` | batch_id, source_row, ax_entity (sheet name), contract_code, project_group, project_code, project_name, customer_code, billing_customer_code, billing_customer_name, agreement_no, line_no, job_number, job_start, vehicle_desc, vehicle_plate, vehicle_key, serial_raw, device_key, sim, network, service_code, service_desc, charge_type (`ΧΡΕΩΣΗ`/`ΜΗ_ΧΡΕΩΣΗ`), quantity, billing_frequency, last_invoice_code, last_invoice_date, stopped, postponed, service_start, service_end (NULL when `1900-01-01`), manager, status_code, business_line, product, trans_type (unit_price, discount, line_total in Phase 9). Unique `(batch_id, agreement_no, line_no)`; duplicates are removed before load (1.2). |
| `unit_snapshot_row` | batch_id, source_row, snapshot_at, company, unit_name, unit_group, identifier_raw, device_key, vehicle_key, last_data_received, last_data_days, unit_sim, tags, product_type, make, product_info, status, created_date, unit_model, date_allocated, tracker_type |

Indexes: `device_key` and `vehicle_key` on all three line tables, `(period, source_type, status)` on `import_batch`.

### 4.3 `recon` schema: results

| Table | Key columns |
|---|---|
| `recon_run` | period, status (`queued`, `running`, `succeeded`, `failed`, `published`), td_batch_ids[], ax_batch_ids[], unit_batch_id, rule_set_version, engine_version, started_by, started_at, finished_at, totals (jsonb), integrity_ok |
| `device_result` | run_id, device_key, td_company, td_unit_name, td_services, td_invoice_no, td_region, ax_billing_customer_code, ax_vehicle, ax_entities[], ax_products[], unit_status, last_data_days, product_info, unit_model, sim, created_date, outcome (`matched_id`, `matched_vehicle`, `routes`, `template`, `standby`, `once`, `ended_line_still_invoiced`, `unexplained`, `ax_only`), review_reason, unexplained_group, probable_swap, customer_id (td_cost, ax_monthly_value in Phase 9) |
| `customer_result` | run_id, customer_id, ax_devices, td_devices, one count column per outcome, gap (3dt_only − ax_only), flag (euro columns in Phase 9) |
| `active_unit_finding` | run_id, device_key, company, unit_name, product_type, finding (includes `g4s_internal`) |
| `billing_overdue_line` | run_id, ax line id, billed_through, days_overdue |
| `period_kpi` | one row per published run: everything currently in `dash_history.csv`, plus match % (euro figures in Phase 9). Feeds the trend charts. |

### 4.4 Review workflow (outlives runs)

| Table | Key columns |
|---|---|
| `review_case` | subject_type (`device`, `customer`), subject_key, opened_in_period, state (`open`, `investigating`, `resolved`, `approved_exception`), assignee_id, due_date, resolution_code |
| `case_note` | case_id, author_id, body, created_at |
| `case_event` | case_id, from_state, to_state, actor_id, at |

A case is keyed by device or customer, not by run, so a device that stays unexplained for three months carries one case with its history. New runs link to open cases automatically.

### 4.5 `audit` schema

`audit_log`: actor_id, action, entity, entity_id, before (jsonb), after (jsonb), ip, user_agent, at. Written by API middleware for every create, update, delete, login, export, permission change, and dashboard share or unshare. Append-only (no UPDATE/DELETE grant for the app role). Passwords and tokens never reach `before`/`after`, and IP addresses are kept only for the retention period in section 8.

---

## 5. Import pipeline

Each uploaded file is its own `import_batch`. A period can hold any number of batches per source type; the run uses every `ready` batch for the period. For unit listings it uses the latest snapshot taken on or before the latest 3DT invoice date for the period. The November 2026 listing (26/11) qualifies; v2's "closest after the period end" rule matched no file. The user can override the choice, and the run page shows how old the snapshot is, with a warning if it is more than 14 days from the period end.

1. **Upload.** Drag several files at once, any mix of types. Files stream to the file store (limit 50 MB each, `.xlsx`, `.xls`, `.csv`). SHA-256 computed; an identical file already imported is refused with a link to the earlier batch.
2. **Detect.** Source type from headers (the profile's required columns), not from the file name. Header row found by scanning the first 20 rows for the best match to the profile (finds row 4 in the unit listing). Period from the sheet name (invoice), from the title line (unit listing). For AX agreements the period is always the one chosen at upload. The date in the file name (`14-12-2026` belongs to the November run) only raises a warning if it is more than 45 days after the period end.
3. **Parse** in the worker with python-calamine. Every sheet that matches the profile is read; AX sheet names become `ax_entity`. IMEI, SERIAL, SIM and Identifier are always read as text. AX lines are de-duplicated here (1.2).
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
| `GET /runs/{id}/products`, `/services`, `/unexplained`, `/active-findings`, `/overdue`, `/ended-lines` | breakdowns |
| `GET /runs/{id}/compare/{other_run_id}` | device and customer movement between two runs |
| `POST /runs/{id}/exports` `{format: xlsx \| csv, view}` | export job; `xlsx` reproduces today's `Reconciliation_YYYY-MM_Greece.xlsx` sheet names and headers (euro columns, if today's workbook has any, come back in Phase 9) |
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
| Administrator | everything, including users, roles, settings, profiles, unlock periods, edit the system default dashboard |
| Billing manager | upload, confirm, run, publish, lock periods, edit rules and mappings, export, own and share dashboards |
| Analyst | upload, run, work cases, edit mappings, export, own and share dashboards; no rules, no publish |
| Viewer | read published runs, own and share dashboards |
| Auditor | read everything including the audit log; change nothing (can view dashboards shared with them, cannot create) |

Permissions are fine-grained (`imports:create`, `runs:publish`, `rules:edit`, `users:manage`, `audit:read`, `dashboards:create`, `dashboards:share`, `dashboards:edit_default`, ...) so roles can be adjusted without code changes. `finance:view` arrives with Phase 9. The API checks permissions on every endpoint; the UI only hides what the user can't use.

### 6.6 Dashboards

| Method and path | Purpose |
|---|---|
| `GET /dashboard-widgets` | widget catalogue: types, config JSON schemas, allowed filter dimensions |
| `GET /dashboards` | own dashboards, dashboards shared with the user or their roles, and the system default |
| `POST /dashboards`, `GET/PATCH/DELETE /dashboards/{id}` | create, read, save layout (`If-Match` required), delete own |
| `POST /dashboards/{id}/copy` | copy any dashboard the user can see into a new one they own |
| `POST /dashboards/{id}/reset` | drop the user's copy of the default |
| `GET/POST /dashboards/{id}/shares`, `DELETE /dashboards/{id}/shares/{share_id}` | share with a user or role (owner only) |
| `POST /runs/{id}/widget-data` | body: list of widget configs; returns data for all widgets in one call |

Rules:

- Widget data is always computed with the **viewer's** permissions, never the owner's, so a shared dashboard never grants extra access.
- Filters accept only the catalogue's dimensions: customer, company, product, service, region, business line, unit status and outcome. `widget-data` reuses the queries behind `/runs/{id}/devices` and `/customers`, so a widget's number always equals the filtered grid. There are no user-defined measures, formulas or SQL.
- A dashboard the user can't see returns 404, not 403, so its existence isn't revealed.

---

## 7. Front end

### 7.1 Navigation

Left sidebar, 252 px, collapsible: **Dashboards** (own, shared with me, default), **Reconciliation**, **Customers**, **Devices**, **Cases**, **Trends**, then a divider and **Imports**, **Rules & mappings**, **Administration** (Users, Roles, Import profiles, Settings, Audit log, System). Top bar: period picker (defaults to the latest published period), global search by IMEI, plate, SIM or customer, user menu.

### 7.2 Dashboard (landing page)

Answers "how did this month land, and what do I chase first" in one screen. The layout below is the **system default dashboard**. Each user can change it:

- **Edit mode:** add, remove, drag and resize widgets from the catalogue (6.6). Each widget can have its own filters.
- **Saving:** the user's first save creates their personal copy. "Reset to default" deletes that copy and shows the default again.
- **Sharing:** a user can share a dashboard with named users or roles, read-only. Anyone who can see a shared dashboard can copy it.
- **Period:** widgets follow the global period picker.
- **Drill-down:** clicking a widget opens the device list with the same filter, showing the same count.
- **Retired widgets:** a widget type that no longer exists shows a "widget no longer available" placeholder instead of breaking the page.

Widget catalogue: KPI card, outcome stacked bar, 12-month trend, top-N customers by gap, unexplained matrix, import status strip, device-list snippet. The drag-and-resize grid needs `react-grid-layout` (MIT licence; to approve in Phase 6).

1. KPI row: 3DT invoiced devices · matched (count and %, with change vs last month) · unexplained · ended line still invoiced · AX only · active units not billed by anyone. (Euro KPIs in Phase 9.)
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
- Dates in `dd/MM/yyyy`, times in Europe/Athens, numbers in `el-GR` format (euro values from Phase 9).
- Dark mode via CSS variables.
- Keyboard: `/` focuses search, `j`/`k` move through grid rows, `Esc` closes drawers.
- Grids virtualised (TanStack Virtual) so 18,000-row device lists scroll without paging; server-side filtering and sorting.
- WCAG 2.1 AA contrast on every status colour; check with axe in CI.

---

## 8. Security and data protection

The data includes IMEIs, SIM phone numbers, vehicle plates and the names of private individuals, so it is personal data under GDPR.

- Data minimisation: drop `email`, `email2`, `Υπόλοιπο Πελάτη` (customer balance), and the AX staff columns other than `Διευθυντής` at import.
- Passwords with argon2id. At go-live, local accounts **without MFA** (owner's decision, 20 Dec 2026). **OPEN:** TOTP for Administrator is recommended, because the data includes private individuals; if it is refused, the risk is recorded in ADR 0005. Microsoft Entra ID (OIDC) single sign-on stays a later option.
- Hosting: **OPEN**. Until IT and the person responsible for data protection approve a host, no real data leaves the owner's machine. Development and CI use anonymised fixtures only.
- Retention: 24 months covers uploaded files **and** database rows that name people, SIMs or plates (staging, results, cases, audit IP addresses). A retention job removes batches older than that, with their staging rows, and keeps only the aggregate counts in `period_kpi`. This is the one exception to "staging is never edited", and each removal is logged. **OPEN:** the legal basis for processing data about private individuals, to be confirmed by the data owner.
- Password-reset email: the SMTP call has a 10 s timeout and one retry layer with jittered backoff.
- Sessions in httpOnly, Secure, SameSite=Lax cookies; CSRF token on writes; login rate-limited and locked after repeated failures.
- Postgres roles: `app_rw` (no DDL, no access to `audit` updates), `app_migrate` (DDL, used only by Alembic), `reporting_ro`.
- Uploaded files stored read-only, encrypted at rest on the volume or bucket, retained 24 months (configurable), deletion logged.
- Every export logged in the audit trail with the filters used.
- Secrets in environment variables loaded from `.env` locally and from the host's secret store in production; `.env` is in `.gitignore`.

---

## 9. Repository layout for VS Code

The repository is `billing-consolidation` (GitHub, private). Its root already holds the project starter: `CLAUDE.md`, `.claude/settings.json` (deny rules and the test hook that runs when Claude stops), `.github/`, `docs/decisions/`. The layout below goes in that root, not in a `billing-portal/` subfolder.

Dependencies: the packages listed below are candidates, not approvals. Each is approved at the start of the phase that first needs it, with what it does, who maintains it and why the standard library won't do. Candidates to defer or drop: pandas (calamine rows plus plain Python may be enough for the engine), react-hook-form and zod, shadcn/ui, i18next before Phase 6, and Procrastinate (see the fallback in section 3).

```text
billing-consolidation/
├── .devcontainer/            devcontainer.json, docker-compose.dev.yml
├── .vscode/                  extensions.json, launch.json, settings.json, tasks.json
├── .github/workflows/        ci.yml
├── CLAUDE.md                 project rules for Claude Code (see 9.3)
├── docker-compose.yml        postgres, api, worker, web, (optional) minio
├── .env.example
├── backend/
│   ├── pyproject.toml        uv-managed, Python 3.13, uv.lock committed; candidates: fastapi,
│   │                         sqlalchemy[asyncio], asyncpg, alembic, pydantic-settings,
│   │                         procrastinate, python-calamine, openpyxl, pandas, argon2-cffi,
│   │                         structlog, pytest, pytest-asyncio, httpx, testcontainers,
│   │                         ruff, mypy, pip-audit
│   ├── alembic/              migrations
│   ├── app/
│   │   ├── main.py           FastAPI app, routers, middleware
│   │   ├── config.py
│   │   ├── db/               engine, session, models (one module per schema)
│   │   ├── auth/             login, sessions, RBAC dependency
│   │   ├── api/v1/           routers: auth, users, periods, imports, runs, results,
│   │   │                     cases, customers, rules, settings, audit, health,
│   │   │                     dashboards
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
│       ├── golden/           hand-checked totals: anonymised set (CI) and the real
│       │                     November 2026 set (marker real_data, local only)
│       ├── unit/             fast tier, no Docker: run by the Stop hook on every change
│       └── api/              needs Postgres (testcontainers): CI and on request
└── frontend/
    ├── package.json          react, @tanstack/react-router, @tanstack/react-query,
    │                         @tanstack/react-table, @tanstack/react-virtual, tailwindcss,
    │                         shadcn/ui, echarts-for-react, react-dropzone, i18next,
    │                         zod, react-hook-form, react-grid-layout, openapi-typescript,
    │                         openapi-fetch,
    │                         vitest, @testing-library/react, playwright, @axe-core/playwright
    └── src/
        ├── api/              generated client (npm run gen:api)
        ├── routes/           dashboards, reconciliation, customers, devices, cases,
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

GitHub Actions on every push: ruff, mypy, pytest against a Postgres service container, front-end lint, type-check, vitest, Playwright smoke test against `docker compose up`, axe accessibility check on the dashboard. Migrations are tested by upgrading an empty database and downgrading one step. Dependency vulnerability scan: `pip-audit` on `uv.lock` and `npm audit --audit-level=high`; a high finding fails the build. Secret scanning and push protection are turned on in the GitHub repository settings, as far as the GitHub account's plan allows for a private repository. No secrets in CI: tests fake external services and keep state in temporary directories.

Speed checks for the "slower than Excel" rejection: a local-only test (`pytest -m real_data`) times the import of the three real files (target under 60 s) and a full run (target under 2 min). A Playwright test scrolls the 18,000-row device grid and fails above 100 ms per frame. **OPEN:** confirm these targets.

### 9.3 `CLAUDE.md` starter

These rules are merged into the existing root `CLAUDE.md` (done 20 Dec 2026).

```markdown
# Billing Consolidation Portal

- Read docs/implementation_plan_v2.1.md before starting a phase. Work one phase at a time.
- Device key: trim, upper-case, remove whitespace. Never match on anything else first.
- The reconciliation engine (backend/app/recon) is pure Python with no DB or HTTP imports.
  It takes DataFrames and a rule set and returns DataFrames. Test it without Postgres.
- Every change to recon must keep tests/golden passing. Golden values are worked out by
  hand, never copied from engine output. If one changes on purpose, the owner approves it
  first, and it changes in the same commit with the reason in the message.
- All DB access goes through SQLAlchemy in backend/app/db. No raw SQL in routers.
- Every endpoint declares its permission with Depends(require("...")).
- Never log IMEIs, SIMs, plates or customer names at INFO level.
- Front end calls the API only through src/api (generated). Run `npm run gen:api` after
  changing a schema.
- Real source files never go in the repo. Fixtures are anonymised.
```

---

## 10. Delivery phases

Each phase ends with its acceptance check passing. Estimates assume one developer working with Claude Code, with no fixed date (owner, 20 Dec 2026). Each phase is built as a series of small commits, about 100 to 1,000 lines each, and each one starts from a failing test.

v2.1 puts the engine first. The riskiest assumption is that the numbers are right, so phases 1 to 3 prove them on files, without a database, before the API and UI are built on top.

| Phase | Deliverable | Acceptance check | Estimate |
|---|---|---|---|
| 0. Skeleton | Repo, dev container, Docker Compose (Postgres 16, API, worker, web), CI with the dependency scan, `/health`, empty React shell with sidebar, minimal login and `require()` permission dependency with one seeded admin | `docker compose up` gives a page at :5173 and a green `/api/v1/health/ready`; an endpoint without a session returns 401 | 3 days |
| 1. Fixtures and parsers (pure Python) | Anonymised fixtures (200 devices across all three sources, built from the real files on the owner's machine, with IMEIs, names, SIMs and plates replaced); the three parsers with detection, text-typed keys and AX de-duplication; hand-checked counts for the fixtures | Parsers read the fixtures with the hand-checked counts. Locally, the real files give the re-derived counts in section 1 (change 7). A renamed column produces a clear error | 4 days |
| 2. Engine (pure Python) | `recon` package ported from `monthly_recon.py` with all sheets read, the active-in-period rule, `ended_line_still_invoiced`, `g4s_internal`, billing-currency check, integrity checks; golden tests | Golden totals reproduced on fixtures (CI) and on the real set (local); integrity checks pass; reading only the first sheet makes a regression test fail | 6 days |
| 3. Schema and import pipeline | Alembic migrations for section 4; seed roles, permissions, rules from the two `.txt` files and `STBY_PAT`; COPY loader, batch lifecycle, import APIs | Migrations go up and down cleanly; the seed is idempotent; the three files import with the section 1 counts; re-uploading a file is refused | 6 days |
| 4. Runs and results API | Run job, publish, all result endpoints, exports (xlsx matching today's workbook sheets, csv), trends, compare | An automated test compares the export's sheet names and headers with a fixture list taken from `Reconciliation_2026-11_Greece.xlsx` | 4 days |
| 5. Auth and admin | Sessions, full RBAC, users and roles screens, audit log and viewer, settings, password reset, login rate limit | Permission matrix test: every endpoint × every role returns the expected 2xx/403 | 4 days |
| 6. Dashboards and analysis UI | Per-user dashboards (6.6, 7.2), Reconciliation, Customers, Devices, Trends and Imports screens; i18n el/en | Playwright: upload three fixture files, confirm, run, publish, see KPIs. As an Analyst, add a KPI widget filtered to one customer, save and reload: it is unchanged, and its count equals the device grid's. Share it with a Viewer, who sees it read-only and can copy it; reset brings back the default. axe finds no serious violations; grid scroll target met | 16 days |
| 7. Review workflow and rules UI | Cases, notes, bulk actions, rule editor with preview, mapping queue | A device left unexplained across two runs keeps one case with both periods in its history | 5 days |
| 8. Hardening and go-live | Backups (nightly pg_dump plus WAL archiving), restore drill, retention job (24 months, section 8), load test with 12 months of data, deployment guide, user guide. Needs an approved host (OPEN) | A restore from backup onto a clean host reproduces the last published run's totals; import and run times meet the targets | 4 days |
| 9. Euro figures | Migration adding the cost and price columns; `finance:view`; gap valuation (section 2, step 9); euro KPIs and widgets; permission-specific response models; a test that no euro field reaches a user without `finance:view` in JSON, xlsx, widget data or the audit log | Leak test passes for every role | 4 days |
| 10. Optional | AI monthly summary over `period_kpi` and top cases (provider-agnostic, off by default); Power BI reporting views; scheduled import from a shared folder; Entra ID SSO; TOTP if not done earlier | Decided after go-live | |

Total for phases 0 to 8: about 52 working days (v2 said 40; the main differences are dashboards, the engine-first order and a realistic UI estimate). Phase 9 adds about 4.

### 10.1 Migration of history

Import `dash_history.csv` into `period_kpi` so the trend chart starts with November 2026. Earlier device-level history does not exist and is not reconstructed.

---

## 11. Decisions that need your call

Answered by the owner on 20 December 2026 and recorded as ADRs in `docs/decisions/`.

1. **Financial data.** Decided: no euro figures before Phase 9; cost and price are not imported until then (ADR 0001).
2. **AX lines with an end date before the period.** Decided: they don't count as billing; a device on the invoice with only such lines gets its own outcome, `ended_line_still_invoiced` (ADR 0002).
3. **Units under the company `G4S`.** Decided: still disregarded on the invoice side, and reported in the active-units check as their own category, `g4s_internal` (ADR 0003).
4. **Hosting.** **OPEN.** Recommended: a company Linux VM or Azure (EU region) with Docker Compose and a managed Postgres, approved by IT and the data owner. Needed before Phase 8 and before any real data leaves the owner's machine (ADR 0004, proposed).
5. **Sign-in.** Decided: local accounts without MFA at go-live. **OPEN:** whether Administrators still get TOTP, which is recommended (ADR 0005).
6. **Per-user dashboards.** Decided: a widget catalogue with per-widget filters, sharing with users or roles, copying, and the 7.2 layout as the default, all in Phase 6 (ADR 0006).

---

## 12. Open data questions

- The November invoice total was quoted as 17,796 earlier. The file has 17,776 unique IMEIs plus 10 rows with a blank IMEI, which makes 17,786, not 17,796, so the gap of 20 is still unexplained. The import preview will show unique IMEIs and blank rows separately, so the source of the difference can be confirmed with 3DTracking.
- ~~Are sheets `41` and `49` two AX legal entities or two business lines?~~ Answered: business lines, 41 = monitoring and 49 = subscriptions (20 Dec 2026).
- Is the AX export always taken mid-month (this one is dated 14 December for the November invoice)? The "active in period" rule in section 2 uses the period's start and end, never the export date, so a mid-month export is fine. Lines changed in AX after the export date are not seen; the run page shows the export date.
- ~~The counts in sections 1.2 and 1.4 need deriving again (change 7).~~ Done 20 Dec 2026; see `backend/tests/fixtures/EXPECTED.md`.
- ~~Which columns are dropped from AX: check against the real header (1.2).~~ Done 20 Dec 2026.
