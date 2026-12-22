# Phase 6 slice 1: dashboard API and permissions — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The backend for per-user dashboards: permissions, widget catalogue, dashboards and shares, the seeded default, and `POST /runs/{id}/widget-data`.

**Architecture:** A pure `app/dashboards/catalogue.py` (no DB, no HTTP) holds the widget types and their pydantic config models. `app/db/dashboards.py` holds every query (visibility, CRUD, copy, reset, shares). `app/api/v1/dashboards.py` and a widget-data route in `app/api/v1/widgets.py` stay thin. Widget counts call the same `app/db/results.py` functions as the grids.

**Tech stack:** FastAPI, pydantic, SQLAlchemy async, Alembic, pytest. No new dependency.

**Spec:** `docs/specs/phase-6.json` (slice 1 and the must-haves on permissions, catalogue, dashboards API, default dashboard, widget data).

Commands run in `backend/`: fast tier `uv run pytest -q tests/unit`; DB tier `uv run pytest -q tests/api` (needs `docker compose up -d postgres`); `uv run ruff check app tests alembic`, `uv run ruff format app tests alembic`, `uv run mypy`.

## Global constraints

- Every endpoint declares its permission with `Depends(require("..."))`; no raw SQL in routers.
- Each new route gets a hand-written row in `tests/api/test_permission_matrix.py`.
- Widget data uses the viewer's permissions (through `readable_run`) and the grid's own queries.
- Migrations are new files, added to `alembic/applied_migrations.json` with their SHA-256 (CRLF read as LF) in the same commit.
- Audit rows go through `app/db/audit.record` with an allow-list per entity; the layout holds filter values (customer keys), which are business data, not secrets, so they may be audited.
- Expected numbers come from `tests/fixtures/EXPECTED.md`, typed by hand.
- No euro fields. No IMEIs, SIMs, plates or customer names logged at INFO or above.
- Test-first, one test at a time; run the new test and read the failure before writing code.

## Review focus

1. A dashboard shared with a role reaches a user who gains the role later, and stops reaching one who loses it: Task 5 test.
2. A Viewer opening a Billing manager's shared dashboard on an unpublished run gets 404 from widget-data, never the data: Task 7 test.
3. A stored layout with a retired or unknown widget type still loads, and widget-data returns `retired` for it while the others return data: Task 7 test.
4. Deleting a user's account is never done (deactivate only), but a deactivated owner's shared dashboards must stop being editable by anyone else and stay visible to grantees: Task 5 test (grantee still sees it; nobody else can PATCH).
5. Two saves racing on one dashboard: the second, with the old ETag, gets 412 and changes nothing: Task 5 test.

---

### Task 1: Dashboard permissions and seed

**Files:**
- Modify: `app/auth/permissions.py`
- Test: `tests/api/test_seed.py`

**Interfaces:**
- Produces: permission codes `dashboards:read`, `dashboards:create`, `dashboards:share`, `dashboards:edit_default`.

- [ ] **Step 1: Write the failing test.** In `test_roles_get_the_phase_5_permissions_of_plan_6_5` (rename to `..._phase_6_...`), add to the hand-written lists: every role gets `dashboards:read`; Administrator, Billing manager, Analyst and Viewer get `dashboards:create` and `dashboards:share`; only Administrator gets `dashboards:edit_default` (it already holds all). Auditor gets `dashboards:read` only.
- [ ] **Step 2: Run** `uv run pytest -q tests/api/test_seed.py` — expect FAIL on the missing codes.
- [ ] **Step 3: Implement.** Add the four codes with descriptions to `PERMISSIONS`; add them to the role sets as above.
- [ ] **Step 4: Run** the seed tests and `uv run pytest -q tests/unit` — expect PASS (the matrix test does not change yet: no new routes).
- [ ] **Step 5: Commit** `feat(auth): dashboard permissions`.

### Task 2: Service and business-line filters on the device grid

**Files:**
- Modify: `app/db/results.py` (`DeviceFilter`), `app/api/v1/results.py` (`run_devices`)
- Test: `tests/api/test_results_api.py`

**Interfaces:**
- Produces: `DeviceFilter(outcome, company, customer, product, unit_status, region, probable_swap, service: str | None = None, business_line: str | None = None)`; query parameters `service` and `business_line` on `GET /runs/{id}/devices`.

- [ ] **Step 1: Write the failing test** `test_device_filters_by_service_and_business_line`:
  ```python
  assert _n(c, run_id, "service=Google") == 124          # EXPECTED.md, Phase 4 table
  assert _n(c, run_id, "service=Google&outcome=matched_id") == 70
  assert _n(c, run_id, "service=Nothing") == 0
  b41, b49 = _n(c, run_id, "business_line=41"), _n(c, run_id, "business_line=49")
  assert b41 > 0 and b49 > 0
  assert _n(c, run_id, "business_line=50") == 0
  ```
- [ ] **Step 2: Run** it — expect FAIL (unknown parameters are ignored, so 188 ≠ 124).
- [ ] **Step 3: Implement.** `service` matches `DeviceResult.td_services.any(value)`; `business_line` matches `DeviceResult.ax_entities.any(value)` (the AX sheet name, `41` or `49`). Both free text (sheet names come from the profile).
- [ ] **Step 4: Run** the results tests — PASS.
- [ ] **Step 5: Commit** `feat(results): filter devices by service and business line`.

### Task 3: Widget catalogue (pure) and `GET /dashboard-widgets`

**Files:**
- Create: `app/dashboards/__init__.py`, `app/dashboards/catalogue.py`, `app/api/v1/dashboard_widgets.py`
- Modify: `app/api/v1/__init__.py` (include router)
- Test: `tests/unit/test_widget_catalogue.py`, `tests/api/test_dashboards_api.py` (new)

**Interfaces:**
- Produces:
  - `DIMENSIONS = ("customer", "company", "product", "service", "region", "business_line", "unit_status", "outcome")`
  - `class Filters(BaseModel, extra="forbid")`: one optional field per dimension, same types as the device-grid query parameters (outcome, region and unit_status as the `Literal`s in `app/api/v1/results.py`; move those Literals to `app/dashboards/catalogue.py` and import them back into `results.py`, or to a shared module, so both use one definition).
  - Config models, all `extra="forbid"`, each with `filters: Filters = Filters()`:
    - `kpi_card`: `kpi: Literal["devices", "td_devices", "matched", "unexplained", "ended_line_still_invoiced", "ax_only", "active_not_billed"]`
    - `outcome_bar`, `unexplained_matrix`, `import_status`: filters only (`import_status` takes no filters: empty model)
    - `trend_12m`: no fields
    - `top_customers_by_gap`: `n: int = Field(10, ge=1, le=50)`
    - `device_list`: `limit: int = Field(20, ge=1, le=200)`
  - `WIDGETS: dict[str, WidgetType]`, `WidgetType(name: str, version: int, config: type[BaseModel], dimensions: tuple[str, ...])`; every type is version 1.
  - `validate_widget(type_: str, version: int, config: dict[str, Any]) -> BaseModel` raises `UnknownWidget` for a type or version not in `WIDGETS`, `pydantic.ValidationError` for a bad config.
  - `GET /api/v1/dashboard-widgets` (`dashboards:read`) → `list[WidgetTypeOut(name, version, config_schema: dict, dimensions: list[str])]`, `config_schema` = `config.model_json_schema()`.
- [ ] **Step 1 (unit): failing tests** — `test_the_catalogue_has_the_seven_types` (`set(WIDGETS) == {"kpi_card", "outcome_bar", "trend_12m", "top_customers_by_gap", "unexplained_matrix", "import_status", "device_list"}`); `test_a_filter_outside_the_dimensions_is_refused` (`{"kpi": "matched", "filters": {"plate": "x"}}` raises); `test_an_unknown_kpi_is_refused`; `test_an_extra_field_is_refused`; `test_an_unknown_type_or_version_is_unknown_widget` (`("pie", 1)` and `("kpi_card", 2)`).
- [ ] **Step 2:** run each, read the failure, implement `catalogue.py`, run again — PASS. One test at a time.
- [ ] **Step 3 (API): failing test** `test_the_catalogue_lists_seven_types_with_schemas` as a Viewer and as an Auditor: 200, seven names, each `config_schema["type"] == "object"`.
- [ ] **Step 4:** implement the router; PASS. Add matrix row `("GET", "/api/v1/dashboard-widgets"): EVERYONE`; run the matrix test — PASS.
- [ ] **Step 5: Commit** `feat(dashboards): widget catalogue`.

### Task 4: Migration for the personal copy, audit entities and the seeded default

**Files:**
- Create: `alembic/versions/20261222_0010_dashboard_default_copy.py`
- Modify: `app/db/models/dashboards.py`, `alembic/applied_migrations.json`, `app/db/audit.py` (`ALLOWED`), `app/db/seed.py`, `app/dashboards/catalogue.py` (default layout)
- Test: `tests/api/test_migrations.py` (up and down, existing pattern), `tests/api/test_seed.py`, `tests/unit/test_widget_catalogue.py`, `tests/unit/test_audit_allowlist.py`

**Interfaces:**
- Produces:
  - Column `core.dashboard.is_default_copy boolean NOT NULL DEFAULT false`, partial unique index `uq_dashboard_one_default_copy_per_owner (owner_id) WHERE is_default_copy`.
  - Layout shape (stored in `layout` JSONB): `{"widgets": [{"id": str, "type": str, "version": int, "config": dict, "x": int, "y": int, "w": int, "h": int}]}`.
  - `DEFAULT_LAYOUT: dict` in `catalogue.py`: six `kpi_card` (kpis in the order td_devices, matched, unexplained, ended_line_still_invoiced, ax_only, active_not_billed), then `outcome_bar`, `trend_12m`, `top_customers_by_gap` (n=10), `unexplained_matrix`, `import_status`; a 12-column grid (layout left to the implementer).
  - Audit entities `dashboard` (`_COMMON | {"owner_id", "name", "layout", "schema_version", "is_system_default", "is_default_copy"}`) and `dashboard_share` (`_COMMON | {"dashboard_id", "grantee_user_id", "grantee_role_id", "granted_by", "granted_at"}`).
- [ ] **Step 1: failing tests** — unit: `test_the_default_layout_validates` (every widget passes `validate_widget`; types in the order above; ids unique). DB: `test_the_default_dashboard_is_seeded_once` (after seeding twice, exactly one row with `is_system_default` and `owner_id IS NULL`, its layout equals `DEFAULT_LAYOUT`); migration up/down test covers 0010. Unit allow-list test: the two new entities hold no field named like a secret (existing test's pattern).
- [ ] **Step 2:** write the migration (autogenerate, then review), the model column, add the file and its SHA-256 to `applied_migrations.json`; seed the default if missing (never overwrite an edited default); add the allow-lists.
- [ ] **Step 3: Run** unit and DB tiers — PASS (including `test_applied_migrations.py`).
- [ ] **Step 4: Commit** `feat(dashboards): default dashboard and personal-copy column`.

### Task 5: Dashboards CRUD with visibility, ETag and audit

**Files:**
- Create: `app/db/dashboards.py`, `app/api/v1/dashboards.py`
- Modify: `app/api/v1/__init__.py`, `tests/api/test_permission_matrix.py`
- Test: `tests/api/test_dashboards_api.py`

**Interfaces:**
- Produces (in `app/db/dashboards.py`):
  - `Kind = Literal["own", "shared", "default"]`
  - `async def visible(db, user: User) -> list[tuple[Dashboard, Kind]]` — own (excluding the user's default copy, which is returned as `default` in place of the system default), shared with the user or any of their current roles, and the system default (or the user's copy of it).
  - `async def get_visible(db, user: User, dashboard_id: int) -> tuple[Dashboard, Kind]` raises 404 `Problem` if not visible.
  - `def etag(d: Dashboard) -> str` — quoted string from `id` and `updated_at`.
  - `def can_edit(user: User, d: Dashboard) -> bool` — owner with `dashboards:create`, or `d.is_system_default` and `dashboards:edit_default`.
- Routes (`app/api/v1/dashboards.py`, prefix `/dashboards`):
  - `GET ""` (`dashboards:read`) → `list[DashboardSummary(id, name, kind, owner_id, editable: bool)]`
  - `POST ""` (`dashboards:create`) body `DashboardIn(name: str (1..100), layout: Layout)` → 201 `DashboardOut(id, name, kind, owner_id, editable, layout, schema_version)` with `ETag`
  - `GET "/{id}"` (`dashboards:read`) → `DashboardOut` with `ETag`; 404 if not visible
  - `PATCH "/{id}"` (`dashboards:read`, edit rights checked in code) body `DashboardPatch(name: str | None, layout: Layout | None)`; `If-Match` required (428 missing, 412 stale, same wording as settings). Not visible → 404; visible but not editable → 403. PATCH on the system default by a user without `dashboards:edit_default` but with `dashboards:create` creates or updates their personal copy (`is_default_copy`, owner = user) and returns it; without `dashboards:create` → 403.
  - `DELETE "/{id}"` (`dashboards:read`) owner only (404/403 as above), 204; the system default cannot be deleted (403).
  - `Layout` validates every widget with `validate_widget`, but on read a stored widget with an unknown type is returned as is (Task 7 shows the placeholder).
  - Audit actions `dashboard.create`, `dashboard.update`, `dashboard.delete`, in the same transaction.
- [ ] **Step 1: failing tests**, one at a time, each read before code:
  - `test_an_analyst_creates_reads_and_lists_a_dashboard` (201, ETag; GET equals body; listed as `own`, `editable` true)
  - `test_everyone_lists_the_default` (each of the five roles sees exactly one `default`)
  - `test_an_auditor_cannot_create` (403)
  - `test_a_bad_widget_config_is_422` (filter `plate`)
  - `test_someone_elses_dashboard_is_404` (Viewer GET/PATCH/DELETE on an Analyst's unshared one → 404)
  - `test_a_stale_if_match_is_412_and_changes_nothing`; `test_patch_without_if_match_is_428`
  - `test_saving_the_default_as_an_analyst_makes_their_own_copy` (PATCH default → copy returned, `kind` `default`; another Analyst still sees the seeded layout; a second PATCH updates the same copy, not a new one)
  - `test_only_an_administrator_edits_the_system_default` (Administrator PATCH changes the seeded row)
  - `test_an_auditor_cannot_save_the_default` (403)
  - `test_create_update_delete_are_audited` (three rows, `entity == "dashboard"`, actor = the analyst)
- [ ] **Step 2:** implement until each passes.
- [ ] **Step 3:** add matrix rows: `GET /dashboards` EVERYONE, `POST /dashboards` `{A, B, N, V}`, `GET/PATCH/DELETE /dashboards/{dashboard_id}` EVERYONE (they pass the permission check; ownership answers 404). Run the matrix test — PASS.
- [ ] **Step 4: Commit** `feat(dashboards): create, read, save and delete dashboards`.

### Task 6: Copy, reset and shares

**Files:**
- Modify: `app/db/dashboards.py`, `app/api/v1/dashboards.py`, `tests/api/test_permission_matrix.py`
- Test: `tests/api/test_dashboards_api.py`

**Interfaces:**
- Consumes: Task 5's `get_visible`, `can_edit`, `etag`.
- Routes:
  - `POST "/{id}/copy"` (`dashboards:create`) body `{name: str | None}` (default `"<name> (copy)"`) → 201 `DashboardOut`, owner = caller, not a default copy. Not visible → 404.
  - `POST "/{id}/reset"` (`dashboards:read`): `{id}` must be the system default; deletes the caller's personal copy if any; 204 either way.
  - `GET "/{id}/shares"` (`dashboards:share`) owner only → `list[ShareOut(id, grantee_user_id, grantee_role, granted_at)]`
  - `POST "/{id}/shares"` (`dashboards:share`) owner only, body exactly one of `{user_id}` or `{role}` (role code) → 201; duplicate → 409; unknown user or role → 422; the system default and personal copies cannot be shared (409).
  - `DELETE "/{id}/shares/{share_id}"` (`dashboards:share`) owner only → 204.
  - Audit actions `dashboard.copy` (entity `dashboard`), `dashboard.reset`, `dashboard_share.create`, `dashboard_share.delete`.
- [ ] **Step 1: failing tests**, one at a time:
  - `test_a_viewer_copies_a_dashboard_shared_with_them` (Analyst shares with the Viewer's user id; Viewer sees it as `shared`, `editable` false, PATCH → 403; copy → 201, own, editable)
  - `test_an_auditor_sees_a_shared_dashboard_but_cannot_copy` (GET 200; copy 403)
  - `test_a_role_share_follows_role_membership` (share with `viewer`; a user given the role later sees it; after the role is removed, 404)
  - `test_reset_drops_the_personal_copy` (after reset the list shows the seeded default; reset again → 204)
  - `test_only_the_owner_manages_shares` (another Analyst → 404 on GET shares of an unshared one, 403 on one shared with them)
  - `test_a_deactivated_owners_shared_dashboard_stays_visible_and_read_only` (deactivate the owner via `DELETE /users/{id}`; grantee GET 200, PATCH 403)
  - `test_copy_reset_and_shares_are_audited`
- [ ] **Step 2:** implement until each passes.
- [ ] **Step 3:** matrix rows: copy `{A, B, N, V}`; reset EVERYONE; shares GET/POST/DELETE `{A, B, N, V}`. Run the matrix test — PASS.
- [ ] **Step 4: Commit** `feat(dashboards): copy, reset and share dashboards`.

### Task 7: `POST /runs/{id}/widget-data`

**Files:**
- Create: `app/db/widgets.py` (data per widget type), `app/api/v1/widgets.py`
- Modify: `app/db/results.py` (add `async def count_devices(db, run_id: int, f: DeviceFilter) -> int` sharing `DeviceFilter.clauses()` with `devices`), `app/api/v1/__init__.py`, `tests/api/test_permission_matrix.py`
- Test: `tests/api/test_widget_data_api.py`

**Interfaces:**
- Consumes: `validate_widget` and `Filters` (Task 3), `readable_run` (`app/api/v1/runs.py`), `DeviceFilter` with service and business line (Task 2).
- Route: `POST /api/v1/runs/{run_id}/widget-data` (`runs:read`), body `{"widgets": [{"id": str, "type": str, "version": int, "config": dict}]}` (at most 50) → `{"results": [{"id": str, "status": "ok" | "retired" | "invalid", "data": dict | None}]}`, in request order. Unknown type or version → `retired`; a config that fails validation → `invalid` (the others still return). Run not readable → 404 for the whole call.
- `data` per type (counts only, no euros):
  - `kpi_card`: `{"value": int, "previous": int | None}` — `devices` = every device of the run (both sides, as the grid counts them); `td_devices` = devices `on_invoice`; `matched` = matched_id + matched_vehicle on the 3DT side, plus `"percent": float` with the Phase 4 formula; `unexplained`, `ended_line_still_invoiced`, `ax_only` = device count of that outcome; `active_not_billed` = the run's `not_invoiced_anywhere` active finding count. Each count applies the widget's filters through `count_devices`. `previous` = the same on the previous published run, or null.
  - `outcome_bar`: `{"segments": {outcome: count}}` over the 3DT side outcomes, with filters.
  - `trend_12m`: the last 12 `period_kpi` rows (the `/trends` query).
  - `top_customers_by_gap`: the first `n` customers ordered by `abs(td_count - ax_count)` desc, from the customers query.
  - `unexplained_matrix`: the `/unexplained` rows, with filters.
  - `import_status`: per source type, ready / warnings counts for the run's period, plus the run's `finished_at` and `published_at`.
  - `device_list`: the first `limit` rows of the device grid with filters, as `DeviceOut`.
- [ ] **Step 1: failing tests**, one at a time (fixture run from `_ran`, Analyst unless said):
  - `test_a_kpi_widget_count_equals_the_grid_for_every_dimension`: for each dimension, one value present in the fixture (customer `542655552`, company `PKEA_BBP`, product `SFM`, service `Google`, region `greece`, business_line `41`, unit_status `Active`, outcome `unexplained`), a `kpi_card` with `kpi="devices"` and that filter equals the length of `/devices` with the same filter; and against the hand values from EXPECTED.md: customer `542655552` → 44, outcome `unexplained` → 34, region `greece` → 169.
  - `test_unfiltered_kpis_equal_the_hand_counts`: `td_devices` 169, `unexplained` 34, `ax_only` 12 (EXPECTED.md).
  - `test_a_retired_widget_does_not_break_the_others` (`{"type": "pie"}` → `retired`; a kpi_card in the same call → `ok`).
  - `test_an_invalid_config_is_invalid_not_422`.
  - `test_a_viewer_gets_404_for_an_unpublished_run_even_through_a_shared_dashboard` (Billing manager shares a dashboard with the Viewer; Viewer posts its widgets for the unpublished run → 404; after publish → 200).
  - `test_outcome_bar_segments_sum_to_td_devices` (169).
- [ ] **Step 2:** implement until each passes. Check the exact on-invoice rule for `td_devices` and matched % against `app/db/results.py` KPI code; reuse it, don't rewrite it.
- [ ] **Step 3:** matrix row `("POST", "/api/v1/runs/{run_id}/widget-data"): EVERYONE`; run it — PASS.
- [ ] **Step 4: Commit** `feat(dashboards): widget data for a run`.

### Task 8: OpenAPI client and records

**Files:**
- Modify: `../frontend/openapi.json`, `../frontend/src/api/schema.d.ts`, `CHANGELOG.md`, `../CLAUDE.md` (decision line), `docs/specs/phase-6-slices.md` (new, Phase 5 format), `docs/decisions/0006-per-user-dashboards.md` (permission names and the personal-copy rule; status stays accepted, addendum dated)
- [ ] **Step 1:** `uv run python -m app.export_openapi > ../frontend/openapi.json`; in `frontend/`, `npm run gen:api`, `npm run typecheck`, `npm test`.
- [ ] **Step 2:** full checks: `uv run pytest -q tests/unit`, `uv run pytest -q tests/api`, ruff check and format, mypy — all green.
- [ ] **Step 3: Commit** `docs: Phase 6 slice 1 records` (client regeneration in the same commit as `chore(api): regenerate client` if preferred, apart from docs).
