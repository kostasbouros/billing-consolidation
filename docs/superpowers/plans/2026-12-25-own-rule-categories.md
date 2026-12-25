# Own Rule Categories Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Users create their own rule categories, and rules with conditions on a chosen field, without any own category changing match %.

**Architecture:** A rule becomes a list of conditions tested against a device's facts (company, customer, product...). The built-in categories keep their place in the engine; own categories run last and are stored beside the outcome. Categories and rules are saved together as one rule-set version.

**Tech Stack:** Python 3.13, FastAPI, SQLAlchemy, Alembic, Postgres; React, TypeScript, Vitest, Playwright. No new package.

**Spec:** `docs/superpowers/specs/2026-12-25-own-rule-categories-design.md` (approved 2026-12-25)

## Global Constraints
- `app/recon` stays pure Python: no database, HTTP or openpyxl import.
- Every existing golden value stays the same. New expected values are counted by hand from the raw fixture cells, without engine code, and **shown to the owner before the commit that adds them**.
- An existing test may change only where it builds a request or calls a changed signature. Its expected values may not change, except for the new Excel columns named in Tasks 5 and 11.
- New migrations only, each with its SHA-256 in `backend/alembic/applied_migrations.json` in the same commit. A migration may not break the app version before it.
- Every endpoint declares `Depends(require("..."))`. After an API change, regenerate `frontend/openapi.json` and the client (commands in `CLAUDE.md`).
- Screen texts go into both `frontend/src/i18n/en.json` and `el.json`.
- Category names, patterns and condition values never reach logs, audit rows or the AI provider.
- Dashboard speed on twelve full-size months: 1 s, and 2 s with a split.
- Commit on a branch, never on `main`. Ask the owner before each push and merge.

## Review Focus
1. **A rule with no condition, or an empty value,** would match every device: refused with its rule number (Task 2).
2. **A device with no company, customer or product:** no condition matches it (Task 1).
3. **A Greek name typed without accents or in capitals** ("ΑΘΗΝΑ" for "Αθήνα") still matches (Task 1).
4. **Two people editing categories at once:** the second save gets 409 and overwrites no name (Task 6).
5. **A month published before this change** still opens in Devices, Customers, Trends and Excel, with no category (Task 7).

## Files
| File | Responsibility |
|---|---|
| `backend/app/recon/rules.py` | conditions, rules, own categories, which one wins |
| `backend/app/recon/engine.py` | builds each device's facts; applies own categories last |
| `backend/app/db/rules.py`, `reference.py`, `api/v1/rules.py` | store, load, preview and save a version |
| `backend/app/api/v1/rule_categories.py` (new) | category names, for every screen that shows one |
| `frontend/src/rules/RuleEditor.tsx`, `CategoryList.tsx` (new) | one rule's form; the list of categories. `RulesPage.tsx` keeps the draft, preview and save |
| `frontend/src/rules/categories.ts` (new) | hook that loads the names, and the name in the current language |

---

# Part 1: rules on more fields (branch `feat/rule-conditions`)

### Task 1: Conditions in the engine

**Files:**
- Modify: `backend/app/recon/rules.py`, `backend/app/recon/engine.py`
- Test: `backend/tests/unit/recon/test_rules.py`, `backend/tests/unit/recon/test_engine_rules_vehicles.py`

**Interfaces (produces, in `rules.py`):**
```python
FieldName = Literal["3dt_company", "customer", "product", "ax_product", "service",
                    "unit_group", "tags", "unit_status"]
Op = Literal["is", "contains", "starts_with", "pattern"]
Facts = Mapping[FieldName, tuple[str, ...]]      # a missing key means no value

def fold(text: str) -> str                       # no accents, casefolded, runs of spaces made one
def company_facts(company: str | None) -> Facts

@dataclass(frozen=True)
class Condition:
    field: FieldName
    op: Op
    value: str

# Pattern keeps compile(text, category, ...) and gains:
#   Pattern.of(category, conditions: Sequence[Condition], *, valid_from=None, valid_to=None)
#   Pattern.matches(facts: Facts) -> bool        # every condition matches
# RuleSet.classify(facts: Facts, period: Period) -> Category | None
# RuleEntry gains conditions: tuple[Condition, ...] = ()   # empty: text is a company pattern
```

- [ ] **Step 1: Write the failing condition tests**

```python
@pytest.mark.parametrize(("op", "value", "name", "expected"), [
    ("is", "g4s kenya  limited", "G4S Kenya Limited", True),
    ("is", "G4S Kenya", "G4S Kenya Limited", False),
    ("contains", "kenya", "G4S Kenya Limited", True),
    ("starts_with", "kenya", "G4S Kenya Limited", False),
    ("contains", "ΑΘΗΝΑ", "Δήμος Αθήνας", True),
])
def test_a_condition_ignores_case_accents_and_extra_spaces(op, value, name, expected) -> None:
    rule = Pattern.of(Category.ONCE, [Condition("customer", op, value)])
    assert rule.matches({"customer": (name,)}) is expected

def test_every_condition_must_match_and_one_of_several_values_is_enough() -> None:
    rule = Pattern.of(Category.ONCE, [
        Condition("customer", "is", "ACME"), Condition("service", "is", "Google")])
    assert rule.matches({"customer": ("ACME",), "service": ("Basic", "Google")})
    assert not rule.matches({"customer": ("ACME",), "service": ("Basic",)})

def test_a_missing_or_empty_value_never_matches() -> None:
    rule = Pattern.of(Category.ONCE, [Condition("product", "contains", "a")])
    assert not rule.matches({})
    assert not rule.matches({"product": ("",)})
```

- [ ] **Step 2: Run them.** `uv run pytest -q tests/unit/recon/test_rules.py` in `backend/`. Expected: fails on importing `Condition`.
- [ ] **Step 3: Implement the interface above.** `op="pattern"` is allowed on `3dt_company` only and keeps today's behaviour, including Standby's upper-cased match from the start and testing `""` for a device with no company. Change existing `classify("X", ...)` calls in the tests to `classify(company_facts("X"), ...)`.
- [ ] **Step 4: Run the file again.** Expected: all pass.
- [ ] **Step 5: Write the failing engine tests**

```python
def test_a_built_in_rule_can_test_the_customer_its_company_belongs_to() -> None:
    # Device 1 is matched, so ACME belongs to customer C1; device 2 is then also C1's.
    rs = RuleSet(frozenset(), {Category.ONCE: (
        Pattern.of(Category.ONCE, [Condition("customer", "is", "Customer C1")]),)})
    assert {k: o for k, (o, _) in by_key(run([inv("1"), inv("2")], [ax("1")], rs)).items()} == {
        "1": Outcome.MATCHED_ID, "2": Outcome.ONCE}
```
Add `test_a_rule_reads_each_field_of_the_unit_listing`, parametrised over `product` (`product_info`), `unit_group`, `tags` and `unit_status`: one invoiced device whose unit row holds the value `"X1"` becomes `ONCE` with `is "X1"`, and `UNEXPLAINED` with `is "X2"`.

- [ ] **Step 6: Run them.** Expected: fail, because the engine only passes the company.
- [ ] **Step 7: Build the facts in `engine.py`.** Move the company-to-customer step (now "Step 8") to just after step 3; it depends only on `MATCHED_ID`, which nothing later changes. Add `_facts(...) -> Facts`, used at step 4 and for active units at step 7. The customer's name follows `db.results.customer_names`: the last `billing_customer_name` in sort order among the code's active charged lines, else the code; with no code, the 3DT company.
- [ ] **Step 8: Set `ENGINE_VERSION = "3"` and run the fast tier.** `uv run pytest -q tests/unit`. Expected: all pass, with no golden value edited.
- [ ] **Step 9: Commit.** `feat(recon): rules test customer, product and other fields`

### Task 2: Store, load and save conditions

**Files:**
- Create: `backend/alembic/versions/20261225_0020_rule_conditions.py`
- Modify: `backend/app/db/models/core.py`, `backend/app/db/rules.py`, `backend/app/db/reference.py`, `backend/app/api/v1/rules.py`
- Test: `backend/tests/api/test_rules_api.py`, `backend/tests/api/test_migrations.py`

**Interfaces:**
- Consumes: `Condition`, `RuleEntry.conditions` from Task 1.
- Produces: nullable column `core.rule.conditions` (JSONB); `RuleIo` as `{category, conditions: [{field, op, value}], valid_from, valid_to, note}`, which replaces `pattern`.

Storage rules:
- `conditions` NULL means a row from before. It is read as one condition on `3dt_company`: op `pattern`, or `is` for `disregard`. Old rows are not updated.
- A new row holding exactly one company pattern, or a disregarded company, also fills `pattern` as today. Any other new row stores `pattern = '(?!)'`, which matches nothing, so the previous app version ignores the rule instead of misreading it.

- [ ] **Step 1: Write the failing tests**
  - `test_the_seeded_rules_read_as_company_conditions`: every condition has field `3dt_company`; op is `is` for `disregard` and `pattern` for the rest.
  - `test_a_saved_rule_comes_back_with_its_conditions`: save `[{"field": "customer", "op": "is", "value": "ACME"}, {"field": "product", "op": "contains", "value": "SFM"}]`; `GET /rules` returns the same list, and version 1 is unchanged.
  - `test_a_rule_that_cannot_work_is_refused_with_its_number`, 422 whose title starts `rule 2:` for each of: no conditions; value `"  "`; op `pattern` on `customer`; an invalid pattern; `disregard` with anything but one `3dt_company` `is`.
  - Existing tests: build requests with `conditions` in place of `pattern`. `CATCH_ALL_MOVES` stays as it is.
- [ ] **Step 2: Run them.** `docker compose up -d postgres`, then `uv run pytest -q tests/api/test_rules_api.py`. Expected: the new tests fail with 422 or a missing key.
- [ ] **Step 3: Implement.** Limits: 1 to 10 conditions, value 1 to 500 characters. Validation stays in `_engine_rules`.
- [ ] **Step 4: Run** that file, `tests/api/test_migrations.py` and `tests/unit/test_applied_migrations.py`. Expected: pass.
- [ ] **Step 5: Regenerate the API client.** The front end stops compiling until Task 3, so commit the two together.

### Task 3: The rule form

**Files:**
- Create: `frontend/src/rules/RuleEditor.tsx`
- Modify: `frontend/src/rules/RulesPage.tsx`, both i18n files
- Test: `frontend/src/rules/RulesScreen.test.tsx`, `frontend/src/i18n/greek.test.tsx`

**Interfaces (produces):** `RuleEditor({ rule, n, period, onChange, onRemove })`, where `rule` is the generated `RuleIo` and `n` its number on screen.

- [ ] **Step 1: Write the failing tests**
  - `a new rule starts with one empty condition, and a second can be added and removed`.
  - `the preview sends the field, comparison and value picked`: expects `{ field: "customer", op: "is", value: "G4S Kenya Limited" }` in the request body.
  - `"pattern" is offered for the 3DT company only`: changing the field from company to customer turns `pattern` into `is`.
  - `an old rule shows as a company pattern, and its text can still be edited`.
  - `the value box suggests the customers of the preview month`.
  - Existing tests keep their assertions and find the text by the new label `Value of condition 1 of rule 2`.
- [ ] **Step 2: Run them.** `cd / && cd /c/Claude_Apps/billing-consolidation/frontend && npx vitest run src/rules`. Expected: fail.
- [ ] **Step 3: Implement.** Suggestions use a `<datalist>` filled from the existing `POST /runs/{id}/filter-values` on the preview month's published run. It returns at most 50, so send the typed text as `search`. Its keys: `3dt_company`→`company`, `customer`→`customer` (use the label), `product`→`product`, `ax_product`→`ax.product`, `service`→`service`, `unit_group`→`unit.unit_group`, `tags`→`unit.tags`. `unit_status` offers Active and Inactive. With no published run there are no suggestions and typing still works.
- [ ] **Step 4: Run** the front-end lint, typecheck and tests. Expected: pass.
- [ ] **Step 5: Commit Tasks 2 and 3.** `feat(rules)!: rules hold conditions on a chosen field`

### Task 4: Finish part 1

- [ ] **Step 1: Look at it running** on a throwaway stack with the fixtures, in Greek and English: add a customer rule to Invoiced once, preview, save, run, and check the device's outcome.
- [ ] **Step 2: Run every check:** unit and database tests, ruff, mypy, front-end lint, typecheck and tests, and the browser tests in containers.
- [ ] **Step 3: Update** `CHANGELOG.md`, `README.md`, `docs/user-guide.md`, `docs/manual/` with new Rules pictures (patterns greyed out), and the Word manual, which is not committed.
- [ ] **Step 4: Commit the documents, then ask the owner** before pushing and opening the pull request.

---

# Part 2: own categories (branch `feat/own-categories`)

### Task 5: Own categories in the engine

**Files:**
- Modify: `backend/app/recon/rules.py`, `backend/app/recon/engine.py`, `backend/app/recon/kpis.py`
- Create: `backend/tests/unit/recon/test_engine_own_categories.py`

**Interfaces (produces):**
```python
AppliesTo = Literal["all", "no_match"]

@dataclass(frozen=True)
class OwnCategory:
    key: str                          # a UUID made by the browser, never changed
    rules: tuple[OwnRule, ...]        # OwnRule: conditions, applies_to, valid_from, valid_to

# RuleSet.own: tuple[OwnCategory, ...] = ()       in the user's order
# RuleSet.own_category(facts, period, *, has_match: bool) -> str | None
# Outcome.OWN_CATEGORY = "own_category";  ActiveFinding.OWN_CATEGORY = "own_category"
# DeviceResult.category: str | None = None;  ActiveUnitResult.category: str | None = None
# kpis()["own_category"]: devices with that outcome, on either side
```

Placement: just after the inactive check and before step 6. `has_match` is false only for `UNEXPLAINED` and `AX_ONLY`. Those two become `OWN_CATEGORY`, keep `review_reason` and lose `probable_swap`; every other outcome keeps its value and only gets `category`. For an active unit, own categories are tried after the built-in rules, with `has_match=False`.

- [ ] **Step 1: Write the failing tests.** One category `"K"` on `customer is "Customer C1"`:
  - `test_a_whole_customer_keeps_its_matches_and_explains_the_rest`: invoiced 1 and 2, AX lines for 1 and 3, all C1. Expected `{"1": (MATCHED_ID, "K"), "2": (OWN_CATEGORY, "K"), "3": (OWN_CATEGORY, "K")}`.
  - `test_only_devices_without_a_match_leaves_matched_ones_alone`: same input with `no_match`; device 1 is `(MATCHED_ID, None)`.
  - `test_other_results_keep_their_outcome_and_get_the_category`, parametrised: matched by vehicle, standby, ended line, inactive not billed.
  - `test_the_first_category_in_the_list_wins`.
  - `test_match_pct_and_3dt_devices_do_not_change`: `match_pct`, `td_units`, `matched` and `name_matched` are equal with and without `"K"`; `td_only` and `ax_only` are both 0 with it.
  - `test_the_gap_closes_and_integrity_passes`: C1's gap is 0, its flag is `own_category`, `check_integrity(...).passed`.
  - `test_a_moved_device_opens_no_swap`.
  - `test_an_active_unit_nobody_bills_is_listed_under_its_category`.
- [ ] **Step 2: Run them.** Expected: fail on importing `OwnCategory`.
- [ ] **Step 3: Implement.** In `_QUIET_FLAGS`, `own_category` goes after `once`.
- [ ] **Step 4: Run the fast tier.** Expected: all pass, golden values untouched. One expected exception: By region in `tests/unit/test_workbook.py` has one column per outcome, so each expected row gains a 0 for `own_category`, placed just before `ax_only`. No other number in it changes.
- [ ] **Step 5: Commit.** `feat(recon): own categories beside the match result`

### Task 6: Store, preview and save categories

**Files:**
- Create: `backend/alembic/versions/20261225_0021_own_categories.py`, `backend/app/api/v1/rule_categories.py`, `backend/tests/api/test_own_categories_api.py`
- Modify: `backend/app/db/models/core.py`, `models/recon.py`, `db/rules.py`, `db/reference.py`, `db/run_job.py`, `db/audit.py`, `api/v1/rules.py`, `api/v1/trends.py`, `dimensions.py`

**Interfaces (produces):**
- Tables: `core.rule_category(id, key UNIQUE, name_el, name_en)`; `core.rule_set_category(rule_set_id, category_id, position)`.
- New columns: `core.rule.own_category_id`, `core.rule.applies_to` (default `'all'`), `recon.device_result.category_id`, `recon.active_unit_finding.category_id`, `recon.customer_result.own_category` (default 0), `recon.period_kpi.own_category` (nullable).
- Checks widened: rule category `own`, outcome `own_category`, finding `own_category`.
- `RuleIo` gains `own_category: str | None` (a key, only with category `own`) and `applies_to`. `RulesIn` and `RuleSetOut` gain `categories: [{key, name_el, name_en}]` in order.
- Preview gains `categories: [{key, before, after}]`, in devices.
- `GET /api/v1/rule-categories`, permission `runs:read`: every category ever saved, `[{key, name_el, name_en, in_use}]`; `in_use` means the latest version lists it.

- [ ] **Step 1: Count the expected values by hand.** From the raw fixture cells, choose one AX customer that has matched, Unexplained and AX-only devices. Count each and record the method in `EXPECTED.md`. **Show the owner the numbers before committing.**
- [ ] **Step 2: Write the failing tests**
  - `test_a_category_and_its_rule_are_saved_together_and_kept_per_version`.
  - `test_the_preview_counts_devices_per_category_and_match_pct_stays`, with Step 1's numbers.
  - `test_a_run_stores_the_category_and_publishing_opens_no_case_for_it`.
  - `test_a_rename_shows_for_past_versions_too`.
  - `test_a_dropped_category_is_not_in_use_but_keeps_its_name`.
  - `test_a_stale_save_renames_nothing` (409, name unchanged).
  - `test_categories_that_cannot_work_are_refused`, 422 for: a rule naming a category not in the list; an empty name; two equal names in one language; `applies_to: "no_match"` on a built-in category.
  - `test_names_and_values_stay_out_of_the_audit_log`.
  - Add the new endpoint to `test_permission_matrix.py`.
- [ ] **Step 3: Run them.** `uv run pytest -q tests/api/test_own_categories_api.py`. Expected: fail.
- [ ] **Step 4: Implement.** Names: 1 to 80 characters, trimmed, both languages; at most 50 categories. Own rules store `pattern = '(?!)'` and one running `position` across all own categories. Write the names after the version check in `save_version`, inside its transaction.
- [ ] **Step 5: Run** the unit and database tiers. Test migration 0021 up and down on a scratch database; the downgrade refuses while a row uses a new value, as 0019's does.
- [ ] **Step 6: Commit.** `feat(rules): save and preview own categories`

### Task 7: Show the category on the lists

**Files:**
- Modify: `backend/app/db/results.py`, `backend/app/api/v1/results.py`, `backend/app/db/exports.py`, and in `frontend/src`: `route.ts`, `devices/DeviceGrid.tsx`, `devices/FilterBar.tsx`, `devices/DeviceDrawer.tsx`, `customers/CustomersScreen.tsx`, `trends/TrendsScreen.tsx`, `reconciliation/tabs.tsx`, `dashboards/widgets/OutcomeBar.tsx`, `styles.css` (`--outcome-own-category`, all three theme blocks), both i18n files
- Create: `frontend/src/rules/categories.ts`
- Test: `backend/tests/api/test_results_api.py` and the test file beside each changed screen

**Interfaces (produces):** `DeviceFilter.category: str | None` (a key) and `"category"` as a blank value; device and active-unit rows carry `category: str | None`; `useCategories(): { name(key: string): string }`, Greek when the interface is Greek and English otherwise.

- [ ] **Step 1: Write the failing tests**
  - API: `category=<key>` returns the hand-counted devices, and `blank=category` all the others. A run stored before the migration returns `category: null` everywhere.
  - Devices: the column shows the name in each language, and the filter offers every category.
  - Drawer: a matched device shows both "Matched by ID" and its category.
  - Customers and Trends show the Own category count, and "—" for months without one.
- [ ] **Step 2: Run them.** Expected: fail.
- [ ] **Step 3: Implement.** Under the category filter, one line says the total can include matched devices.
- [ ] **Step 4: Run** the checks of both tiers and the front end. Expected: pass.
- [ ] **Step 5: Commit.** `feat(web): show own categories on devices, customers and trends`

### Task 8: Manage categories on the Rules page

**Files:**
- Create: `frontend/src/rules/CategoryList.tsx`
- Modify: `frontend/src/rules/RulesPage.tsx`, `RuleEditor.tsx`, both i18n files
- Test: `frontend/src/rules/RulesScreen.test.tsx`

**Interfaces (produces):** `CategoryList({ categories, ruleCounts, onChange })`; a new category's key is `crypto.randomUUID()`.

- [ ] **Step 1: Write the failing tests**
  - `a category is added, named in both languages, and picked in a rule` (checks the preview's request body).
  - `Up and Down change the order sent`.
  - `a category with rules cannot be deleted, and says why`.
  - `"Applies to" starts at All devices and is offered for own categories only`.
  - `the preview shows devices per category before and after`.
  - `changing only a name still needs a preview before saving`.
  - `without rules:edit the list is read-only`.
- [ ] **Step 2: Run them.** Expected: fail.
- [ ] **Step 3: Implement** as in the spec's sketch.
- [ ] **Step 4: Run** the front-end lint, typecheck and tests. Expected: pass.
- [ ] **Step 5: Commit.** `feat(web): create, rename, order and delete own categories`

### Task 9: Finish part 2

- [ ] **Step 1:** Write `docs/decisions/0016-own-rule-categories.md` from the spec, add the dated line to `CLAUDE.md`, and add `test_reporting_views.py` and `test_exports_api.py` to the checks, because both read the changed tables.
- [ ] **Step 2:** Repeat Task 4, Steps 1 to 4. On the running app: create a category for one customer, preview, save, run, publish, and check Devices, the drawer, Customers and Cases in both languages.

---

# Part 3: dashboards, Excel and Power BI (branch `feat/category-reports`)

### Task 10: Category as a dashboard split and filter

**Files:**
- Modify: `backend/app/dashboards/measures.py`, `catalogue.py`, `proposals.py`, `backend/app/dimensions.py` (`BlankDimension`), `backend/app/db/measures.py`, and `frontend/src/dashboards/widgets/common.tsx`
- Test: `backend/tests/api/test_measures_api.py`, `backend/tests/unit/test_measures.py`, `test_proposals.py`, `frontend/src/dashboards/Builder.test.tsx`

- [ ] **Step 1: Write the failing tests**
  - `devices` split by `category` gives Task 6's hand count and a blank row for the rest, and each part equals the Devices list it opens.
  - `connections` does not offer `category`.
  - The AI request holds the word `category` and no category name.
- [ ] **Step 2: Run them.** Expected: fail.
- [ ] **Step 3: Implement** `Dim("category", False, None)`. Rows carry the key, and the label is the name in the interface language. For the AI it means "the user's own rule category of the device".
- [ ] **Step 4: Run** the checks, then ask the owner before running the full-size speed test (`pytest -m load -k measures`). Expected: within 1 s, and 2 s with a split.
- [ ] **Step 5: Commit.** `feat(dashboards): split and filter by own category`

### Task 11: Excel and Power BI

**Files:**
- Create: `backend/alembic/versions/20261225_0022_reporting_categories.py`
- Modify: `backend/app/exports/workbook.py`, `backend/app/db/exports.py`
- Test: `backend/tests/unit/test_workbook.py`, `backend/tests/api/test_reporting_views.py`

**Interfaces:** `build_workbook(..., category_names: Mapping[str, str])`, with English names, as the workbook's other words are English.

- [ ] **Step 1: Write the failing tests**
  - Device detail ends with `category`, By customer ends with `own_category`, and every earlier header is unchanged and in its place.
  - The new last sheet `By category` has `category`, one column per outcome and `Total`. A category of one matched and two own-category devices gives 1, 2 and 3.
  - A category named `=1+1` stays text.
  - `reporting.device_month` ends with `category_id`, `reporting.customer_month` with `own_category`; `reporting.rule_category` has `id, name_el, name_en`, and `portal_reporting` can read it.
  - `tests/fixtures/workbook_headers.json`, the owner's list of today's headers, gains exactly those two headers and the new sheet. The approved design allows this; name it in the commit.
- [ ] **Step 2: Run them.** Expected: fail.
- [ ] **Step 3: Implement.** Use `CREATE OR REPLACE VIEW` with the new columns last, and an explicit `GRANT SELECT` on the new view, because 0012 granted only the views that existed then.
- [ ] **Step 4: Run** both tiers. Expected: pass.
- [ ] **Step 5: Commit.** `feat(exports): own categories in Excel and Power BI`

### Task 12: Finish part 3

- [ ] **Step 1:** Repeat Task 4, Steps 1 to 4, and update the Power BI notes in the documents.
- [ ] **Step 2:** After the merge, with the owner's yes: back up and update the local portal. The owner creates their categories, then each month they want changed is run and published again, oldest first.
