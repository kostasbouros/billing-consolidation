# Billing Consolidation Portal: manual

Draft 4, 2026-12-23. English. Written from the code and docs at commit 67d61a5. The month cycle, lock and unlock, sign-in and settings were replayed on a throwaway stack; see `_plan/verify-report.md` for what was and was not checked. Screenshots (in `img/`) were taken on 2026-12-23 on that throwaway stack, with the anonymised test fixtures, in English, at 958 × 883 pixels.

1. [Installation](01-installation.md): IT administrator
2. [Features](02-features.md): what it does and who may do it
3. [User guide](03-user-guide.md): billing team
4. [Administration](04-administration.md): Administrator

Planning notes: `_plan/inventory.md`, `_plan/toc.md`, `_plan/shots.md`.

## Review notes (open before release)

- Screenshots: 52 are in `img/` and placed in Parts 3 and 4. Still placeholders:
  - terminal output (I-01 to I-04, M-12 to M-15): the commands are already in the text, so plain text blocks may serve better;
  - U-01 (set-password page), U-12 (confirm and replace), U-26 (compare two months): each needs more test data;
  - U-31 and U-37 (another person saved first): each needs two browsers at once;
  - F-02 to F-04 and U-03 (Greek interface): not taken.
- Some shots differ from the plan: U-19 and U-20 share one image; U-34 shows resolving in the case's details, not ticking several cases; U-39 shows the Auditor's menu on Reconciliation, not Cases; U-41 shows the Viewer's Reconciliation without Export.
- Rules and Mappings screenshots show company names from the seeded rules and the fixtures. The rule patterns (for example XPO, ARCESE) are real customer names from `app/recon/default_rules`; check they may appear in a manual before it leaves the team.
- Exact UI labels (buttons, menu, Greek strings) were not read from the i18n catalogue; quoted names come from the README and code.
- Browsers: only Chromium is tested (CI).
- Power BI setup: the README points to section 7 of `docs/deployment.md`, which does not exist in the file.
- Not confirmed: the full list of import issue codes and a glossary of engine outcomes.
- `overdue_grace_days` and `match_pct_alert` are stored but unused today.
- Lock and unlock have no button; the manual gives API commands for them (Part 3, step 9), which were run as written against the current build.
- Draft 2 applied fixes 1–17, draft 3 fixes 18–25 and draft 4 fixes 26–31 from `_plan/verify-report.md`.
- Not yet replayed: the production stack, backup and restore, and the screens listed under "Not tested" in the report.
