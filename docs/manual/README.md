# Billing Consolidation Portal: manual

Draft 5, 2026-12-23. English. Written from the code and docs at commit 67d61a5. The month cycle, lock and unlock, sign-in and settings were replayed on a throwaway stack; see `_plan/verify-report.md` for what was and was not checked. Screenshots (in `img/`) were taken on 2026-12-23 on that throwaway stack, with the anonymised test fixtures, in English. The first batch is 958 × 883 pixels; the second batch (U-01, U-03, U-12, U-26, U-31, U-36, U-37 and F-02 to F-04) is 1522 × 784, because the browser window could not be resized to match. Two months were loaded for the second batch: November from the fixtures, and December from copies of them with a few rows dropped and the invoice sheet renamed. Neither copy is in the repository.

1. [Installation](01-installation.md): IT administrator
2. [Features](02-features.md): what it does and who may do it
3. [User guide](03-user-guide.md): billing team
4. [Administration](04-administration.md): Administrator

Planning notes: `_plan/inventory.md`, `_plan/toc.md`, `_plan/shots.md`.

## Review notes (open before release)

- Screenshots: 61 are in `img/` and placed in Parts 2, 3 and 4. Terminal output for I-01, I-02, M-14 and M-15 is shown as text blocks copied from the test installation. Still placeholders, because they need a production installation with real backups: I-03 (edited `.env`, masked), I-04 (health over TLS), M-12 (backup output) and M-13 (restore drill log). F-01 is a diagram, not drawn yet.
- Some shots differ from the plan: U-19 and U-20 share one image; U-25 and U-26 share one image (Trends with the comparison under it); U-34 shows resolving in the case's details, not ticking several cases; U-39 shows the Auditor's menu on Reconciliation, not Cases; U-41 shows the Viewer's Reconciliation without Export. U-31 and U-37 were made with two tabs of one test user, which the portal treats the same as two people.
- Rules and Mappings screenshots show company names from the seeded rules and the fixtures. The rule patterns (for example XPO, ARCESE) are real customer names from `app/recon/default_rules`; check they may appear in a manual before it leaves the team.
- Exact UI labels (buttons, menu, Greek strings) were not read from the i18n catalogue; quoted names come from the README and code.
- Browsers: only Chromium is tested (CI).
- Power BI setup: the README points to section 7 of `docs/deployment.md`, which does not exist in the file.
- Not confirmed: the full list of import issue codes and a glossary of engine outcomes.
- `overdue_grace_days` and `match_pct_alert` are stored but unused today.
- Lock and unlock have no button; the manual gives API commands for them (Part 3, step 9), which were run as written against the current build.
- Draft 2 applied fixes 1–17, draft 3 fixes 18–25, draft 4 fixes 26–31 and draft 5 fixes 33–35 from `_plan/verify-report.md`. Findings 32 and 36 are screen problems for a code change, not manual errors.
- Not yet replayed: the production stack, backup and restore, and the screens listed under "Not tested" in the report.
