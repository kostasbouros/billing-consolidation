# Billing Consolidation Portal

Reconciles the 3DTracking invoice, the AX agreements and the unit listing for G4S Mobility.
The plan is [docs/implementation_plan_v2.1.md](docs/implementation_plan_v2.1.md); decisions are in [docs/decisions/](docs/decisions/).

Status: Phase 3 (schema and import pipeline). Files can be uploaded, checked, previewed and confirmed
through the API; there are no screens for it yet.

## Run everything with Docker

Needs Docker Desktop.

```sh
cp .env.example .env        # then set POSTGRES_PASSWORD, ADMIN_EMAIL and ADMIN_PASSWORD (12+ chars)
docker compose up --build
```

Open <http://localhost:5173> and sign in with `ADMIN_EMAIL` / `ADMIN_PASSWORD`.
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
curl -b jar $API/imports/1                              # status: uploaded, validating, needs_review or failed
curl -b jar $API/imports/1/issues                       # what the checks found, by sheet, row and column
curl -b jar $API/imports/1/preview                      # counts and the diff against last month
curl -b jar -X POST $API/imports/1/confirm              # needs_review -> ready
```

A CSV needs a little more at upload: an AX CSV its business line (`-F ax_entity=41` or `49`);
an invoice CSV takes its month from `period`, and most of its `End Utc` dates must fall in it.
A newer file for the same month replaces a confirmed one with
`POST /imports/{old}/supersede` and the body `{"by": <new id>}`.

## Reconcile, publish and export (API)

Once a month's three imports are confirmed (`ready`), start a run. It takes every ready invoice and
AX import of the month and the newest ready unit listing, and the worker runs the engine on them.
Publish one run as the month's official one; lock the month when it is final.

```sh
curl -b jar -H 'Idempotency-Key: run-nov-1' -H 'Content-Type: application/json' \
     -d '{"period":"2026-11"}' $API/runs            # 202 {"run_id":1,"job_id":7}; 409 names a missing source
curl -b jar $API/runs/1                              # queued, running, succeeded or failed; totals; integrity_ok
curl -b jar $API/runs/1/kpis                         # headline counts and the period_kpi values
curl -b jar "$API/runs/1/devices?outcome=unexplained&unit_status=Active&limit=200"   # then &cursor=<next_cursor>
curl -b jar $API/runs/1/customers                    # also /products /services /unexplained /active-findings /overdue /ended-lines
curl -b jar -X POST $API/runs/1/publish              # needs integrity_ok; unpublishes the month's earlier run
curl -b jar -X POST $API/periods/2026-11/lock        # needs a published run; refuses uploads, confirm, runs, publish
curl -b jar -X POST $API/periods/2026-11/unlock      # Administrator only
curl -b jar $API/runs/2/compare/1                    # movement from run 1 to run 2; .../devices?from_outcome=&to_outcome= lists one
curl -b jar $API/devices/860123456789012/history     # one device in every published run (any spacing or case)
curl -b jar "$API/trends?from=2026-08&to=2026-12"    # the period_kpi series; history_loaded marks old months
```

To start the trend chart with the months `monthly_recon.py` already counted, load its `dash_history.csv`
once (from `backend/`, with `DATABASE_URL` set as for the seed). It needs exactly the columns the script
writes, loads nothing if any row is bad, can be run again safely, and leaves a month that has a published run alone:

```sh
uv run python -m app.db.load_history path/to/dash_history.csv    # loaded 3 months: 2026-09, 2026-10, 2026-11
```

Viewer and Auditor see published runs only; an unpublished run is a 404 to them. Everyone with
`runs:read` can read results, and `runs:create` (Administrator, Billing manager, Analyst) also sees unpublished runs.

Exports are built by the worker under `UPLOAD_DIR/exports`; poll, then download:

```sh
curl -b jar -H 'Content-Type: application/json' -d '{"format":"xlsx"}' $API/runs/1/exports          # 202 {"export_id":9}
curl -b jar -H 'Content-Type: application/json' \
     -d '{"format":"csv","view":"unexplained","region":"all"}' $API/runs/1/exports                  # views: devices, customers,
curl -b jar $API/exports/9                           # status, file name, rows                     #  unexplained, active-findings, overdue
curl -b jar -OJ $API/exports/9/download              # Reconciliation_2026-11_Greece.xlsx
```

`region` is `greece` (the default), `international` or `all`; it keeps that region's 3DT devices and
the devices that are on no invoice. The xlsx has today's six sheets and headers, with the engine's outcome
names in the cells. Three columns the engine does not produce stay empty: `3dT active hours`, `grp` and the
per-customer `ax_vehicles_without_serial`. CSV is UTF-8 with a BOM; text that starts like a formula
(`=`, `+`, `-`, `@`) gets a leading apostrophe so it cannot run in a spreadsheet.

## Develop locally

Needs [uv](https://docs.astral.sh/uv/) and Node 26. VS Code users can instead "Reopen in Container" (`.devcontainer/`).

```sh
docker compose up -d --wait postgres

cd backend
uv sync
uv run alembic upgrade head
ADMIN_EMAIL=you@example.com ADMIN_PASSWORD='a-long-password' uv run python -m app.db.seed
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
| Database tests (Postgres running) | `uv run pytest -q tests/api` (backend) |
| Lint and types | `uv run ruff check app tests alembic` and `uv run mypy` (backend) |
| Front end | `npm run lint`, `npm run typecheck`, `npm test` (frontend) |
| Regenerate the API client after a schema change | `uv run python -m app.export_openapi > ../frontend/openapi.json` (backend), then `npm run gen:api` (frontend) |

CI (`.github/workflows/ci.yml`) runs all of these, plus `pip-audit`, `npm audit` and a `docker compose up` smoke test.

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
