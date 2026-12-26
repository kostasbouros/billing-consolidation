# Billing Consolidation Portal

Reconciles the 3DTracking invoice, the AX agreements and the unit listing for G4S Mobility.
The plan is [docs/implementation_plan_v2.1.md](docs/implementation_plan_v2.1.md); decisions are in [docs/decisions/](docs/decisions/).

Status: Phases 0 to 8 are built, with three Phase 10 options: Power BI views, folder import and the AI
summary (off by default). Phase 9 (euro figures) and Entra ID sign-in are not built. Go-live waits for
an approved host (ADR 0004).

## Run everything with Docker

Needs Docker Desktop.

```sh
cp .env.example .env        # then set POSTGRES_PASSWORD, ADMIN_EMAIL and ADMIN_PASSWORD (12+ chars)
# and TOTP_ENCRYPTION_KEY, from:
python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
docker compose up --build
```

Open <http://localhost:5173> and sign in with `ADMIN_EMAIL` / `ADMIN_PASSWORD`. As an Administrator
you then set up an authenticator app (see [Sign-in and administration](#sign-in-and-administration)).
The `migrate` service applies migrations and creates that administrator on the first run only.
Changing `ADMIN_PASSWORD` later does not reset it.

Check the API:

```sh
curl http://localhost:5173/api/v1/health/ready   # {"status":"ready","database":"ok"}
curl -i http://localhost:5173/api/v1/auth/me     # 401 without a session
```

API docs: <http://localhost:8000/api/docs>. Stop with `docker compose down` (add `-v` to delete the local database).

## Import files (API)

Open the month, upload the three files (`.xlsx` or `.csv`; one request may carry several), let the
worker import them, then look at the preview and confirm. Uploads are kept in the `uploads` volume
(`UPLOAD_DIR`) under their SHA-256; the same file twice is refused with a link to the first batch.

```sh
API=http://localhost:5173/api/v1
curl -c jar -H 'Content-Type: application/json' -d '{"email":"you@example.com","password":"..."}' $API/auth/login
curl -b jar -H 'Content-Type: application/json' -d '{"period":"2026-11"}' $API/periods
curl -b jar -F period=2026-11 -F files=@invoice.xlsx -F files=@ax.xlsx -F files=@units.xlsx \
     -H 'Idempotency-Key: nov-1' $API/imports          # 202, one batch and job per file
curl -b jar $API/imports/1                              # status: uploaded, validating, needs_mapping, needs_review or failed
curl -b jar $API/imports/1/issues                       # what the checks found, by sheet, row and column
curl -b jar $API/imports/1/preview                      # counts and the diff against last month
curl -b jar -X POST $API/imports/1/confirm              # needs_review -> ready
curl -b jar -H 'Content-Type: application/json' -d '{"name":"Example distributor"}' $API/distributors   # 201 {"id":1,...}; PATCH and DELETE /distributors/1 change and remove it
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' -X PATCH \
     -d '{"name":"Example distributor","region":"Cyprus"}' $API/distributors/1   # its region, for rules; null clears it, not sent keeps it
curl -b jar -H 'Content-Type: application/json' -X PUT -d '{"distributor_id":1}' $API/imports/1/distributor   # whose 3DTracking file it is; null for none, 409 for an AX file or a locked month
```

A CSV needs a little more at upload: an AX CSV its business line (`-F ax_entity=41` or `49`);
an invoice CSV takes its month from `period`, and most of its `End Utc` dates must fall in it.
A month may have several files of each kind; a run puts their rows together, and a row that is in
two is taken from the newer file (ADR 0011). To leave a confirmed file out without removing it, use
`POST /imports/{old}/supersede` and the body `{"by": <new id>}`.

### Files with other headings

If the portal does not recognise a file's headings, the import stops at `needs_mapping`. Say which
column holds what; the match is remembered for later files with the same headings
([ADR 0010](docs/decisions/0010-matching-columns-by-hand.md)).

```sh
curl -b jar $API/imports/1/columns                      # the file's headings with 3 examples each, and what the portal suggests
curl -b jar -H 'Content-Type: application/json' $API/imports/1/columns -d '{
  "source_type": "unit_listing", "header_row": 4, "report_date": "2026-10-01T01:17:00",
  "columns": {"identifier": "Device", "company": "Client", "unit_name": "Unit Name", "status": "State",
              "product_info": "Product Info", "last_data_received": "Last data received"}}'   # 202, read again
```

Needed columns: for the invoice, Invoice, Unit Name, IMEI, Company and Service Name; for the unit
listing, Identifier, Company, Unit Name, Status, Product Info, and Last Data Elapsed or Last data
received; for AX, Συμφωνία, Αρ.Γρ., SERIAL, Αριθμός οχήματος, Κωδ.Πελ.Τιμ., Πελάτης Τιμολόγησης, Job
Number, Ιδιότητα Γρ., Περ.Τιμ/σης, Ημ.Τελ.Τιμ., Έναρξη Υπηρεσίας, Λήξη Υπηρεσίας and PRODUCT. Any
other missing column loads as blank with a warning.

### Remove a file or a month

This can't be undone. It also removes the runs that used the file, with their results and exports;
review cases stay ([ADR 0009](docs/decisions/0009-removing-files-and-months.md)). A locked month, or
one with work in progress, answers 409.

```sh
curl -b jar $API/imports/1/removal                      # what would go: files, runs, exports, months left unpublished, cases
curl -b jar -X DELETE $API/imports/1                    # remove the file
curl -b jar $API/periods/2026-10/removal                # the same for a month
curl -b jar -X DELETE $API/periods/2026-10              # delete the month
```

## Reconcile, publish and export (API)

Once a month's three imports are confirmed (`ready`), start a run. It takes every ready invoice,
AX import and unit listing of the month, and the worker runs the engine on them.
Publish one run as the month's official one; lock the month when it is final.

```sh
curl -b jar -H 'Idempotency-Key: run-nov-1' -H 'Content-Type: application/json' \
     -d '{"period":"2026-11"}' $API/runs            # 202 {"run_id":1,"job_id":7}; 409 names a missing source
curl -b jar $API/runs/1                              # queued, running, succeeded or failed; totals; integrity_ok
curl -b jar $API/runs/1/kpis                         # headline counts and the period_kpi values
curl -b jar "$API/runs/1/devices?outcome=unexplained&unit_status=Active&limit=200"   # then &cursor=<next_cursor>
curl -b jar "$API/runs/1/devices?list=invoiced&blank=product"   # on the 3DT invoice, with no product; list=matched: by ID or vehicle
curl -b jar $API/runs/1/customers                    # each row with customer_name (AX billing name, else the 3DT company); also /products /services /unexplained /active-findings /overdue /ended-lines
curl -b jar -X POST $API/runs/1/publish              # needs integrity_ok; unpublishes the month's earlier run
curl -b jar -X POST $API/periods/2026-11/lock        # needs a published run; refuses uploads, confirm, runs, publish
curl -b jar -X POST $API/periods/2026-11/unlock      # Administrator only
curl -b jar $API/runs/2/compare/1                    # movement from run 1 to run 2; .../devices?from_outcome=&to_outcome= lists one
curl -b jar $API/devices/860123456789012/history     # one device in every published run (any spacing or case)
curl -b jar "$API/trends?from=2026-08&to=2026-12"    # the period_kpi series; history_loaded marks old months; matched is by ID only, name_matched by vehicle: the screens add them
```

To start the trend chart with the months `monthly_recon.py` already counted, load its `dash_history.csv`
once (from `backend/`, with `DATABASE_URL` set as for the seed). It needs exactly the columns the script
writes, loads nothing if any row is bad, can be run again safely, and leaves a month that has a published run alone:

```sh
uv run python -m app.db.load_history path/to/dash_history.csv    # loaded 3 months: 2026-09, 2026-10, 2026-11
```

Viewer, Operations and Auditor see published runs only; an unpublished run is a 404 to them. Everyone with
`runs:read` can read results, and `runs:create` (Administrator, Billing manager, Analyst) also sees unpublished runs.

Exports are built by the worker under `UPLOAD_DIR/exports`; poll, then download:

```sh
curl -b jar -H 'Content-Type: application/json' -d '{"format":"xlsx"}' $API/runs/1/exports          # 202 {"export_id":9}
curl -b jar -H 'Content-Type: application/json' \
     -d '{"format":"csv","view":"unexplained","region":"all"}' $API/runs/1/exports                  # views: devices, customers,
curl -b jar $API/exports/9                           # status, file name, rows                     #  unexplained, active-findings, overdue
curl -b jar -OJ $API/exports/9/download              # Reconciliation_2026-11_Greece.xlsx
```

`region` ("Invoice region" on screen) is `greece` (the default), `international` or `all`; it keeps that region's 3DT devices and
the devices that are on no invoice. The xlsx has today's six sheets and headers, with the engine's outcome
names in the cells, and a seventh sheet, `By category`, for the users' own categories (English names, a deleted one marked `(deleted)`; `inactive_not_billed` devices are left out), and an eighth, `By distributor`, which adds up to all devices in the figures (`No distributor` last, a removed one marked `(removed)`). Its Summary says how many `inactive_not_billed` devices the figures leave out. Three columns the engine does not produce stay empty: `3dT active hours`, `grp` and the
per-customer `ax_vehicles_without_serial`. CSV is UTF-8 with a BOM; text that starts like a formula
(`=`, `+`, `-`, `@`) gets a leading apostrophe so it cannot run in a spreadsheet. The devices and unexplained
CSVs, and the lists behind the KPIs, end with `marked_product` and `marked_status`, set by hand on Devices,
`category_name`, the user's own category, and `distributor_name`; the active-findings CSV has only the last two of
these. The customers CSV ends with `distributor_names`.

The list behind a team KPI (ADR 0006) is an xlsx of its own. It needs `lists:export`, which the Operations
role has too:

```sh
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' \
     -d '{"list":"new_unexplained","filters":{"region":"greece"}}' $API/runs/1/list-exports   # then poll and download as above
```

## Dashboards (API)

Everyone sees the default dashboard and the dashboards shared with them or one of their roles.
Administrator, Billing manager, Analyst, Viewer and Operations also create, copy and share their own; the Auditor only
reads. Saving the default (anyone but an Administrator) makes your own copy of it, and reset drops that copy.
Every write needs the CSRF header (see "Sign-in and administration"); saves need `If-Match` with the ETag.

```sh
CSRF="X-CSRF-Token: $(awk '$6 == "portal_csrf" {print $7}' jar)"
curl -b jar $API/dashboard-widgets                   # the ten widget types, their config schemas and filters
curl -b jar $API/dashboards                          # own, shared and default, with kind and editable
curl -b jar $API/dashboards/grantees                 # people (id and name) and roles to share with
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' -d '{"name":"Fleet","layout":{"widgets":[
     {"id":"k1","type":"kpi_card","version":1,"config":{"kpi":"devices","filters":{"customer":"542655552"}},
      "x":0,"y":0,"w":2,"h":2}]}}' $API/dashboards  # 201 with an ETag
curl -b jar -H "$CSRF" -H 'If-Match: "<etag>"' -H 'Content-Type: application/json' -X PATCH \
     -d '{"name":"Fleet 2"}' $API/dashboards/5       # 412 if someone saved in between
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' -d '{"role":"viewer"}' $API/dashboards/5/shares
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' -d '{}' $API/dashboards/5/copy
curl -b jar -H "$CSRF" -X POST $API/dashboards/<default id from the list>/reset   # back to the default
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' \
     -d '{"widgets":[{"id":"k1","type":"kpi_card","version":1,"config":{"kpi":"unexplained"}}]}' \
     $API/runs/1/widget-data                        # {"results":[{"id":"k1","status":"ok","data":{"value":34,...}}]}
curl -b jar $API/dashboard-measures                  # the approved measures, with the splits and filters each allows
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' \
     -d '{"widgets":[{"id":"m1","type":"measure","version":1,"config":{"measure":"unexplained","break_down_by":"product"}}]}' \
     $API/runs/1/widget-data                        # value, rows (each with its count) and "opens": the grid's filters behind it
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' \
     -d '{"widgets":[{"id":"m2","type":"measure","version":1,"config":{"measure":"unexplained","break_down_by":"product","months":6}}]}' \
     $API/runs/1/widget-data                        # months (period, run_id, value) and table: each product with a count for each month
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' \
     -d '{"widgets":[{"id":"m3","type":"measure","version":1,"config":{"measure":"connections","break_down_by":"product","months":12,"years":2,"change":"previous"}}]}' \
     $API/runs/1/widget-data                        # growth: each month and year also has compared_with, change and percent; each product changes and percents
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' \
     -d '{"widgets":[{"id":"m4","type":"measure","version":1,"config":{"measure":"td_devices","break_down_by":"ax.network_provider","filters":{"ax.service_start.year":"2024"}}}]}' \
     $API/runs/1/widget-data                        # a split and a filter by columns of the files
curl -b jar "$API/runs/1/devices?field=ax.network_provider=COSMOTE&blank=unit.make"   # the devices behind such a part
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' -d '{"dimension":"customer","search":"alpha"}' \
     $API/runs/1/filter-values                      # {"values":[{"key":"542655552","label":"...","devices":44}],"more":false,"blank":0}
```

A widget's count is the device grid's with the same filters (`/runs/{id}/devices` now also takes
`service` and `business_line`). Widget data uses your own rights: a Viewer gets 404 for an unpublished run
even on a dashboard shared by a Billing manager. A retired widget type answers `retired`, a bad config
`invalid`, and one that fails or takes too long
`{"id":"k1","status":"error","data":null,"error":"timeout"}` (or `query_failed`, `time_budget`); the
other widgets still answer. Send only the failed widget again to retry it.

The type `measure` (ADR 0012) needs `DASHBOARD_BUILDER=true` on the server; until then it answers
`retired`, cannot be saved, and the web app keeps the older editor. A combination that is not allowed
answers `invalid` with a `reason`, for example `breakdown_not_allowed`. With `months` (3, 6, 12 or 24)
each earlier month is counted from its published run; a month without one has `null`, not 0.

`change` (`previous` or `year_before`) adds growth or loss, and `years` (2, 3 or 5) the last years, each as
its last loaded month (ADR 0014). `percent` is `null` where there is no month to compare with or it was 0.
`connections` and `subscriptions` are counted from a month's confirmed agreements files, with or without a
run. `GET /dashboard-measures` lists the columns of the files each measure can be split and filtered by:
`ax.*`, `unit.*` and `invoice.*`, and dates as `.year`, `.quarter` or `.month` (`2026`, `2026-Q4`, `2026-11`).
A device takes the values of its rows in its run's files, so one with several AX lines can be in several parts.

With the AI on as well (`AI_SUMMARY_PROVIDER` and its key), it proposes widgets from a request in your own
words (ADR 0013). The worker asks it; read the answer until `status` is `ready` or `failed`. Only the text
is sent, and nothing is saved until you save a dashboard:

```sh
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' \
     -d '{"run_id":12,"text":"unexplained devices of ALPHA for the last 6 months","lang":"en"}' $API/dashboard-proposals   # 202 {"id":5}
curl -b jar $API/dashboard-proposals/5   # {"status":"ready","widgets":[{"type":"measure","config":{...},"names":[...],"why":"..."}],"refused":[],...}
```

A name with `"key":null` fits several values of the run (`options`), or none; choose one before you use the
widget. A second request before the first is answered is a 409, and the 21st in 24 hours a 429.

## Cases, rules and mappings (API)

Publishing a month opens a review case for each unexplained device, or adds the month to the case the
device already has, so a device that stays unexplained keeps one case with every month in its history.
A device that AX does not bill and that is Inactive in the unit listing (`inactive_not_billed`, ADR 0015)
opens no case; publishing resolves its live case as `not_billable`. It is in no count but "all devices":
`curl -b jar "$API/runs/1/devices?outcome=inactive_not_billed"` lists them.
Publishing the month again with another run replaces that month's links; a closed case that already covered the month stays closed. Cases are read with
`cases:read` (not the Viewer or Operations) and worked with `cases:work` (Administrator, Billing manager, Analyst).
Rules are edited by Administrators and Billing managers; mappings by Analysts too.

A rule puts the 3DT devices without a match that meet **all** its conditions in its category. A
condition has a `field` (`3dt_company`, `customer`, `product`, `service`, `unit_group`, `tags`,
`unit_status`, `distributor_region`, `serial`, `3dt_serial`), an `op` (`is`, `contains`, `starts_with`; they ignore case, accents and extra
spaces) and a `value`. `pattern`, a regular expression, works on `3dt_company` only. A device without
the field never meets the condition. A `disregard` rule is one
`3dt_company` `is` with the exact name: only the case is ignored.

Users can add categories of their own (ADR 0016). A version lists them in `categories`, in the order they
are tried; the first with a matching rule wins. Their rules have the category `own` and name one by its key,
may also test `ax_product` and `ax_serial`, and reach every device that meets them. With `"applies_to": "no_match"` they reach
only Unexplained and AX only ones, and with `"td_only"` only Unexplained ones, so AX only devices still show. A matched device keeps its outcome and also gets the category; an Unexplained or AX
only one becomes `own_category`.

```json
{"categories": [{"key": "example-group", "name_el": "Όμιλος Παράδειγμα", "name_en": "Example group"}],
 "rules": [{"category": "own", "own_category": "example-group", "applies_to": "all",
            "conditions": [{"field": "customer", "op": "is", "value": "Example Transport Ltd"}]}]}
```

A rule can test the serial number (ADR 0019): `serial` wherever it is found, `3dt_serial` only for a device on the 3DT
invoice, `ax_serial` only for one AX charges in the month. Spaces and case are ignored. Besides `is`, `contains` and
`starts_with`, these fields take `one_of`, a list of at most 1,000 serials separated by new lines, commas, semicolons
or tabs:

```json
{"category": "own", "own_category": "example-group", "applies_to": "no_match",
 "conditions": [{"field": "serial", "op": "one_of", "value": "860120000000001\n860120000000002"}]}
```

Serials stay in every saved version of the rules; the 24-month retention does not delete them.

A rule can test the region of the device's distributor (ADR 0018). This one puts the devices of a region that are
on the 3DT invoice but not in AX in a category; matched and AX only devices stay as they are:

```json
{"category": "own", "own_category": "billed-in-cyprus", "applies_to": "td_only",
 "conditions": [{"field": "distributor_region", "op": "is", "value": "Cyprus"}]}
```

```json
{"category": "once", "conditions": [
  {"field": "customer", "op": "is", "value": "Example Transport Ltd"},
  {"field": "product", "op": "contains", "value": "SFM"}]}
```

```sh
curl -b jar "$API/cases?state=open&period=2026-11"   # the queue, with each case's months, subject_name and unit_name
curl -b jar $API/cases/7                            # the device as its newest month saw it (device, seen_in_period), history (month, run, outcome), notes, state changes
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' -X PATCH \
     -d '{"state":"resolved","resolution_code":"billed_in_ax"}' $API/cases/7   # a reason is required
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' -d '{"body":"Asked the reseller"}' $API/cases/7/notes
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' \
     -d '{"ids":[7,8],"assignee_id":3}' $API/cases/bulk   # all or nothing, up to 500
curl -b jar $API/rules                              # the latest version; ?version=1 for an older one
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' \
     -d '{"period":"2026-11","rules":[...]}' $API/rules/preview   # devices that would move; writes nothing
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' \
     -d '{"base_version":1,"note":"New Co bills once","rules":[...]}' $API/rules   # 201 {"version":2}
curl -b jar $API/rule-categories                    # every own category ever saved, with its names
curl -b jar "$API/runs/1/devices?category=example-group"   # its devices, whatever their outcome
curl -b jar "$API/runs/1/devices?distributor=1"   # those of a distributor, by its id; ?blank=distributor for those without
curl -b jar $API/customer-aliases/unmapped          # 3DT companies without an AX customer, with suggestions
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' \
     -d '{"items":[{"company":"Acme Ltd","ax_billing_code":"C4"}]}' $API/customer-aliases/bulk
curl -b jar $API/device-marks/products              # the products to choose from: those in the confirmed AX files
curl -b jar -H "$CSRF" -H 'Content-Type: application/json' \
     -d '{"device_keys":["..."],"product":"WITH U CAR","status":"not_billable"}' $API/device-marks   # 201 {"batch_id":3,...}
curl -b jar -H "$CSRF" -X POST $API/device-marks/3/undo   # takes that change back
```

A device mark (up to 5,000 devices at once, all or nothing) is a label: no outcome or count changes. Only
the fields sent change, and `null` clears one. A status is a resolution code and resolves the devices' live
cases. Undo answers 409 once a device was marked again or its case was changed.

Resolution codes: `billed_in_ax`, `not_billable`, `terminated`, `duplicate`, `other`. A rule save is
refused with 409 if `base_version` is not the latest; no version is ever changed, and the next run uses
the latest. A confirmed mapping puts the company's devices under that AX customer in later runs' customer
roll-up; it never changes a device's outcome or a published run. Audit rows hold no IMEI, note text or
company name.

## Go-live and options (Phases 8 and 10)

Installing, backing up and restoring on a server: [docs/deployment.md](docs/deployment.md). What the
billing team does each month: [docs/user-guide.md](docs/user-guide.md).

```sh
docker compose -f docker-compose.yml -f deploy/compose.prod.yml up -d --build   # production stack (nginx on 443)
BACKUP_DIR=/var/backups/portal deploy/backup.sh          # nightly: pg_dump, roles, uploads; Sundays a base backup
BACKUP_DIR=/var/backups/portal deploy/restore_drill.sh   # restores the newest dump into a throwaway Postgres
#   2026-12-23T01:07:14Z portal-...dump restore 2s passed: 1 published months identical
uv run python -m app.run_totals                          # published runs' totals as JSON (backend; the drill compares these)
uv run pytest -m load tests/api -s                       # twelve months at the real files' size, timed (backend, slow)
uv run pytest -m load tests/api/test_load_measures.py -s # dashboards of measures, and widgets over twelve months, own categories included (backend, about six minutes)
```

- **Retention:** the worker deletes, once a day, months older than `retention_months` (setting,
  default 24): files, staging lines, runs, exports and closed cases, and the marks of devices that are in
  no run any more. KPIs stay. Audited as
  `retention.purge`.
- **Power BI:** the `reporting` schema (migrations 0012, 0022 and 0024) has read-only views over published months
  (`period_kpi`, `device_month`, `customer_month`, `review_case`, `rule_category`, `distributor`) for a login holding the role
  `portal_reporting`, which can read nothing else. `device_month` has no names, plates or SIMs;
  leave out its `inactive_not_billed` rows to agree with `period_kpi`. Join its `category_id` to
  `rule_category.id` for the name of a user's own category, which can hold a customer's name, and its `distributor_id` to
  `distributor.id` for the distributor's name.
  Setup: [docs/deployment.md, section 7](docs/deployment.md#7-power-bi-reporting-views).
- **Folder import:** with `IMPORT_WATCH_DIR` set (`deploy/compose.folder-import.yml` mounts a share as
  it), the worker imports `<dir>/2026-11/*.xlsx` (and `<dir>/2026-11/41/*.csv` for an AX CSV) every 5
  minutes, as uploads with no user. Imported files move to `processed/2026-11/`; refused ones go to
  `failed/2026-11/` with a `.txt` saying why. `Thumbs.db`, `desktop.ini`, Excel lock files (`~$...`) and
  names starting with `.` are skipped; a file another program holds open waits for the next look.
  Confirming stays manual.
- **AI summary** (ADR 0007): on in the Docker stack (`AI_SUMMARY_PROVIDER=anthropic`; set it empty to turn
  it off). Roles that start runs can ask for a summary of a published month on the Reconciliation screen.
  Only counts are sent (the month's and last month's KPIs, cases by state), and the screen shows them.
  Put a Claude Console API key in `.env` as `ANTHROPIC_API_KEY=...`, then `docker compose up -d --build`.
  Without it, a request says that the key is missing. `AI_SUMMARY_MODEL` defaults to `claude-opus-5-5`.

  ```sh
  curl -b jar $API/periods/2026-11/summary     # {"enabled":true,"writing":false,"summary":{"text":...,"facts":{...}}}
  curl -b jar -H "$CSRF" -H 'Content-Type: application/json' -d '{"lang":"el"}' $API/periods/2026-11/summary  # 202
  ```
- **Translations** (ADR 0008): Administration > Translations adds a language to the screens, or corrects the
  Greek and English wording, without a release. It uses the AI settings and key above; only the texts of the
  screens are sent. Without a key, people can still type the texts.

## Sign-in and administration

Everyone signs in with an e-mail and password. Administrators also need a code from an authenticator
app (TOTP; [ADR 0005](docs/decisions/0005-sign-in.md)).
- **First sign-in:** the page shows a setup key and an `otpauth://` link. Enter the first code, then
  keep the 8 recovery codes, which are shown only once.
- **Later sign-ins:** they ask for the current code or one recovery code.
- **The key:** the server needs `TOTP_ENCRYPTION_KEY`, a Fernet key, made with the `python -c` line
  above. Without it, setup is refused. Keep the key: if it is lost, every Administrator must be
  reset and enrol again.

Administration (sidebar, for roles that hold one of its permissions) has four pages:
- **Users:** add, rename, change roles, deactivate, and create a one-time set-password link. There
  is no e-mail: copy the link and send it yourself. It works once, for 24 hours, and points at
  `PUBLIC_BASE_URL` (default `http://localhost:5173`).
- **Roles:** which role holds which permission (read-only).
- **Settings:** thresholds and sign-in limits.
- **Audit log:** every change and sign-in, with its before and after.

Sign-in limits are counted over the last 15 minutes:
- **Per account:** after 5 wrong passwords, every sign-in to that account is refused, with the same
  answer as a wrong password, so nobody learns that it is locked.
- **Per address:** after 20 failures, the address gets 429 with `Retry-After`.

Either lock lifts as the failures age out of the window. A session lasts 8 hours, and
`POST /auth/refresh` extends it, but never past 24 hours from sign-in. The limits, the window and
the session length are settings:

```sh
curl -b jar $API/settings/lockout_window_minutes          # value, range and its ETag
curl -b jar -X PATCH $API/settings/lockout_window_minutes \
     -H "X-CSRF-Token: $(awk '$6 == "portal_csrf" {print $7}' jar)" \
     -H 'If-Match: <etag>' -H 'Content-Type: application/json' -d '{"value": 30}'
curl -b jar "$API/audit-log?action=setting.update&limit=20"
```

Every write needs the `X-CSRF-Token` header with the `portal_csrf` cookie's value; the web app sends
it for you.

An Administrator who has lost their authenticator, or their password, is recovered on the server.
Each run is audited and ends the user's sessions:

```sh
uv run python -m app.auth.reset_admin --email admin@example.com --totp       # enrol again at next sign-in
uv run python -m app.auth.reset_admin --email admin@example.com --password   # prints a set-password link
```

In Docker: `docker compose run --rm migrate python -m app.auth.reset_admin --email ... --totp`.

The app connects to Postgres as the role in `DATABASE_ROLE` (`portal_app` in Docker), which may add
audit rows but never change or delete them; migrations run as the owner.

## The web app

- **Language:** Greek by default; switch to English in the account menu (top right). The choice is
  kept in this browser (`portal.lang`).
- **Theme:** "As the system", Light or Dark, in the same menu, kept in `portal.theme`.
- **Menu:** shows only the screens your role opens, plus your dashboards grouped as own, shared with
  you and default. Collapse it with the « button; that is remembered too (`portal.sidebar`).
- **Period:** the month picker at the top of the analysis screens shows each month's published run.
  Roles that start runs also see finished runs that are not published yet, marked "not published".
- **Addresses:** the screen, month, run and filters are in the address, so a link opens the same
  view, for example `http://localhost:5173/#/devices?period=2026-11&run=12&outcome=unexplained`.
  Parts that are wrong or unknown (a month like `2026-13`, a run you can't see) are dropped or
  replaced by the default month.
- **Times:** shown as dd/MM/yyyy in Athens time, except the audit log, which stays in UTC.

### A month on the Imports screen

1. **Choose the month** at the top, or open a new one (roles that may open months; it suggests the
   month after the newest).
2. **Drop the files** (.xlsx or .csv) on the dropzone, or click it to choose them. For a CSV, pick
   its AX business line (41 monitoring, 49 subscriptions) or leave "Not an AX file". Each file is
   sent on its own; a refused one shows the server's reason and the others still go.
3. **Follow each file** through its stages: waiting to be read, being checked, ready for review or
   failed (with its issues).
4. **Review** a file from the month's list: counts, rows per sheet, issues and the change from last
   month. Confirm it, or use **Confirm all** for every file that is ready. A month can have
   several files of each kind, for example one 3DT invoice per reseller: a row that is in two is taken from the newer
   file, and all other rows are kept. A run uses only confirmed files.
5. **Start run** once the three sources show Ready, then **Publish** the finished run. A locked month
   offers none of these and says why.

**Needs columns:** choose **Match columns** and say which column of the file holds each item. The
match is remembered. **Change columns** on the review page corrects it before you confirm.

**Remove** beside a file and **Delete month** beside the month picker (Administrator and Billing
manager) first say what will go, then remove it for good. Deleting a month asks you to type it.

### A dashboard

1. **Open it** from the menu: "Dashboards" opens your default (your own copy of it once you save
   one); your own and shared dashboards are listed under it. The widgets show the month picked at the
   top. A month with no published run says so. A widget that could not load has its own **Retry**.
2. **Click through:** a KPI card, a bar segment, a customer row or a matrix row opens Devices with
   the same filters, so it shows the same count. "3DT invoiced devices", "Matched" and a vehicle match
   open the invoice side only.
3. **Edit** (your own dashboards, or the default, which saves as your own copy): add a widget,
   drag it to move it, drag its edge or corner to resize it, and click it (or ⚙) for its settings; ✕
   removes it. With the keyboard, the arrow keys move the widget you tabbed to and Shift with an
   arrow resizes it. Then Save. If someone else saved first, your changes stay on screen until you
   choose Reload. **Undo** and **Redo** go through your changes, ⧉ duplicates a widget, and leaving
   with unsaved changes asks first. With `DASHBOARD_BUILDER=true`, **Add widget** opens a gallery and
   the settings open in a panel beside the dashboard, which shows each change at once: what to count,
   the split (also by any column of the files), months, years, and growth or loss. With the AI on
   too, **Ask the AI** there proposes widgets from what you type.
4. **New dashboard** starts an empty one and **Rename** renames your own. **Copy** any dashboard you can see, **Share** your own with a person or a role (they can view,
   not change it), **Delete** your own, or **Reset to the default** to drop your copy of it. Delete
   and Reset ask first.

### Reconciliation, Customers and Devices

- **Reconciliation:** six tabs for the month's run, each with its own address
  (`#/reconciliation/overdue?period=2026-11&run=12`). Click a header to sort, type in Filter to keep
  matching rows; Active-units check and Overdue billing also filter by finding or kind on the
  server. **Export** (roles that may export) asks for the invoice region, prepares the file and then offers
  the download.
- **Customers:** one row per customer and side, named from the file that names it (the AX billing
  name, with the code under AX code, else the 3DT company), with the flag filter and, once there are distributors, a distributor filter. Click a row for its figures and
  devices; "Open in Devices" shows them in the device grid.
- **Devices:** every device of the run in one list; more load as you scroll. The filters at the top
  are kept in the address, so a dashboard's click-through lands here already filtered. **With no value
  for** finds devices without a company, product, service, invoice region, business line, category or distributor. Click a row
  for its drawer: the 3DT invoice side, the AX side, the unit listing and the device's months. People who work cases
  can tick devices, or select all that the filters find, and set a product, a status or both by hand:
  a label that changes no figure, with Undo.
- **Keys:** `j` and `k` move the selected row, `Enter` opens it, `Esc` closes the drawer. They do
  nothing while you type in a box. On a row of Devices, `End` and `Home` jump to the last or first
  device.
- **Trends:** the KPIs month by month (a chart and a table that names each month's source), and a
  comparison of two months with a run: devices that moved between outcomes, and customers that
  now have unexplained devices or no longer do.
- **Cases:** the review queue for one state, grouped by assignee. Tick cases to assign them or to
  resolve them with a reason. A case's drawer (`#/cases/7`) shows its months, notes and history, and
  takes a note, a state change or an assignee. A device's drawer links to its open case.
- **Rules & mappings:** your own categories (add, rename, order, delete) and the rule list of the latest version (older versions read-only). Add, change or
  remove rules, each with one or more conditions whose value box suggests what the preview month
  has, preview them on a published month (devices that would move, headline numbers and devices
  per own category, now and with the rules), then save with a note; Save stays off until the rules as they are now have been
  previewed. **Mappings** lists the latest published month's 3DT companies without an AX customer,
  each with its best suggestion picked; tick and confirm, or clear a confirmed mapping.

### Browser tests (Playwright)

They run against a running stack (`docker compose up --build`) and sign in as its seeded
Administrator, so the shell needs the same `ADMIN_EMAIL` and `ADMIN_PASSWORD` the stack was started
with (never read from `.env` by the tests). Install the browser once with
`npx playwright install chromium` (frontend).

```sh
export ADMIN_EMAIL=... ADMIN_PASSWORD=...      # as given to docker compose
npm run e2e          # the acceptance scenarios, matching columns and removing, with axe on every screen
npm run e2e:builder  # the dashboard builder by keyboard and on a phone; after e2e, with DASHBOARD_BUILDER=true
npm run e2e:scroll   # 18,000 devices from a stand-in API: the last one within 1 s of End
```

- `npm run e2e` needs an empty database (`docker compose down -v` first): it opens 2026-11 and
  imports the fixtures; 2026-10 is opened and deleted by the removal test. It makes three users through the API (`e2e-billing@`, `e2e-analyst@`,
  `e2e-viewer@example.test`), and sets up the Administrator's authenticator, keeping its secret in
  `frontend/e2e/.state/` (git-ignored) for a second run on the same stack.
- `E2E_BASE_URL` points the tests elsewhere (default `http://localhost:5173`).

## Develop locally

Needs [uv](https://docs.astral.sh/uv/) and Node 26. VS Code users can instead "Reopen in Container" (`.devcontainer/`).

```sh
docker compose up -d --wait postgres

cd backend
uv sync
uv run alembic upgrade head
ADMIN_EMAIL=you@example.com ADMIN_PASSWORD='a-long-password' uv run python -m app.db.seed
export TOTP_ENCRYPTION_KEY=...                 # see "Run everything with Docker"
uv run uvicorn app.asgi:app --reload           # API on :8000
uv run python -m app.worker                    # import jobs (another terminal)

cd ../frontend
npm ci
npm run dev                                    # shell on :5173, /api proxied to :8000
```

## Tests and checks

| What | Command (directory) |
|---|---|
| Fast tests, no database | `uv run pytest -q tests/unit` (backend) |
| Database tests, all, in parallel (Docker running) | `uv run python tools/test_db.py` (backend; about 5 minutes, starts and removes its own databases) |
| Some database tests | `uv run python tools/test_db.py tests/api/test_runs_api.py` (backend), or with Postgres running `uv run pytest -q tests/api/test_runs_api.py` |
| Load test, twelve months (slow, local) | `uv run pytest -m load tests/api -s` (backend) |
| Lint and types | `uv run ruff check app tests alembic` and `uv run mypy` (backend) |
| Front end | `npm run lint`, `npm run typecheck`, `npm test` (frontend) |
| Browser tests (stack running) | `npm run e2e`, `npm run e2e:scroll` (frontend; see "Browser tests") |
| After adding or upgrading a package | run all of the rows above on the new lock file before committing; a new package can change other packages' types (tests use `httpx2`, which TestClient picks up when installed) |
| Front end on Windows | run `npm test` from a path that starts with a capital `C:` (Git Bash: `cd "C:/..."`); from `c:/` Vitest fails with "failed to find the runner" |
| Regenerate the API client after a schema change | `uv run python -m app.export_openapi > ../frontend/openapi.json` (backend), then `npm run gen:api` (frontend) |

CI (`.github/workflows/ci.yml`) runs all of these, plus `pip-audit`, `npm audit`, a `docker compose up` smoke test and the two browser tests.

## Data

Real source files hold personal data. They stay in `data/` on the owner's machine and are never committed.
Tests use anonymised fixtures only.

The committed fixtures and golden counts were made on the owner's machine with two one-off reference
scripts in `backend/tools/` (see its README). They need pandas, which is not a project dependency:

```bash
python -I backend/tools/make_fixtures.py "<invoice.xlsx>" "<ax.xlsx>" "<unit_listing.xlsx>" backend/tests/fixtures --seed 1
python -I backend/tools/real_counts.py "<invoice.xlsx>" "<ax.xlsx>" "<unit_listing.xlsx>" counts.json
```

Commit the generated fixtures; don't regenerate them in CI. The real-file tests run only on the owner's
machine: `uv run pytest -q -s -m real_data` (backend). With Postgres running, that includes
`tests/api/test_real_pipeline.py`, which loads the November files through the import pipeline and prints
the time for each against the 60 s target.

The parsers read a file and say which source it is:

```python
from pathlib import Path
from app.imports.parse import parse_file

result = parse_file(Path("tests/fixtures/ax.xlsx"))   # InvoiceFile, AxFile or UnitListing
print(len(result.lines), [i.code for i in result.issues])
```
