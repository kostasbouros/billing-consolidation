# Region of a distributor: task plan

Design: `docs/superpowers/specs/2026-12-26-distributor-region-design.md`. Each task starts with a failing test.
Two stacked pull requests.

## PR 1: only 3DT devices without a match
- [ ] `td_only` in `recon/rules.py` and `recon/engine.py`; engine version 4. Test: `tests/unit/recon/test_engine_own_categories.py`.
- [ ] Migration 0025 widens the `applies_to` check. Test: `tests/api/test_own_categories_api.py`, preview and save.
- [ ] Third choice in `RuleEditor.tsx`, both languages, generated client.
- [ ] Documents.

## PR 2: region
- [ ] `distributor_region` as a rule field; `reconcile(regions=...)`. Test: `tests/unit/recon/test_engine_regions.py`.
- [ ] Migration 0026, `Distributor.region`, API and audit. Test: `tests/api/test_distributors_api.py`.
- [ ] Two passes in `reconcile_run`, only when a rule tests region. Test: `tests/api/test_distributor_region_api.py`:
      preview equals run, no case opened.
- [ ] Region on the Distributors list and in the rule editor; old tag relabelled "Invoice region".
- [ ] Speed of a full-size run with and without a region rule.
- [ ] ADR 0018, documents, screenshots, Word manual.

## Before each pull request
Unit tests, `tools/test_db.py`, ruff, mypy, front-end lint, types and tests, browser tests.
