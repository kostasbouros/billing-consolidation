# Billing Consolidation Portal: manual

Draft 12, 2026-12-24. English. First written from the code and docs at commit 67d61a5. The month cycle, lock and unlock, sign-in and settings were replayed on a throwaway stack; see `_plan/verify-report.md` for what was and was not checked. Draft 6 followed the UI/UX fixes of pull request 40. Draft 7 adds the ready-made dashboards, the lists behind their cards and the Operations role of pull request 41 (merged as 6d58f1f), and all screenshots (in `img/`) were retaken for it on 2026-12-23 on a throwaway stack with the anonymised test fixtures, in English, 1280 × 800 at double resolution. Two months were loaded: November from the fixtures, and December from copies of them with a few rows dropped and the invoice sheet renamed. Neither copy is in the repository. Draft 8 adds the Connections dashboard of pull request 44 with one new screenshot (U-47), taken on 2026-12-24 with the November fixtures and made-up agreements for the months before. Draft 9 adds marking many devices at once (pull request 45) with one new screenshot (U-48), and the six other pictures of Devices (F-03, F-04a, F-04b, U-23, U-24, U-46) were retaken the same day with the same two months. All the other screenshots were then retaken too, so every menu lists Connections, the sign-in pages show the language menu and Administration shows Translations. U-18 now shows December, which has overdue lines. The AI answers in M-12 come from a stand-in, not from a real model. Draft 10 adds matching columns by hand and removing files and months, with six new screenshots (U-49 to U-54). The pictures of Imports (U-07 to U-15) and of Roles (M-06) were retaken the same day, because those screens have new buttons and permissions. October's file is a copy of the anonymised unit listing with three headings renamed. Draft 11 adds several files of one kind in a month and Confirm all, with one new screenshot (U-55, invoices made from rows of the anonymised one), and retakes the pictures of Imports that show files waiting. Draft 12 adds the dashboard builder with three new screenshots (U-56 to U-58) and arranging widgets by dragging, and retakes the 22 pictures of dashboards, Devices and Trends the same day, on a throwaway stack with the anonymised November fixtures, a December copy with a few rows dropped, and made-up agreements for the earlier months. This December differs a little from the one in the older pictures. The builder is on only in U-56 to U-58.

1. [Installation](01-installation.md): IT administrator
2. [Features](02-features.md): what it does and who may do it
3. [User guide](03-user-guide.md): billing team
4. [Administration](04-administration.md): Administrator

Planning notes: `_plan/inventory.md`, `_plan/toc.md`, `_plan/shots.md`.

## Review notes (open before release)

- Screenshots: 80 are in `img/` and placed in Parts 2, 3 and 4. Terminal output for I-01, I-02, M-14 and M-15 is shown as text blocks copied from the test installation. Still placeholders, because they need a production installation with real backups: I-03 (edited `.env`, masked), I-04 (health over TLS), M-12 (backup output) and M-13 (restore drill log). F-01 is a diagram, not drawn yet.
- Some shots differ from the plan: U-19 and U-20 share one image; U-25 and U-26 share one image (Trends with the comparison under it); U-34 shows resolving in the case's details, not ticking several cases; U-39 shows the Auditor's menu on Reconciliation, not Cases; U-41 shows the Viewer's Reconciliation without Export. U-31 and U-37 were made with two tabs of one test user, which the portal treats the same as two people.
- Rules and Mappings screenshots: the rule patterns are real customer names from `app/recon/default_rules`, so they are greyed out in the images.
- Exact UI labels (buttons, menu, Greek strings) were not read from the i18n catalogue; quoted names come from the README and code.
- Browsers: only Chromium is tested (CI).
- Power BI setup (Part 1) was written from the code and compose files and has not been tried.
- Not confirmed: the full list of import issue codes and a glossary of engine outcomes.
- `overdue_grace_days` and `match_pct_alert` are stored but unused today.
- Lock and unlock have no button; the manual gives API commands for them (Part 3, step 9), which were run as written against the current build.
- Draft 2 applied fixes 1–17, draft 3 fixes 18–25, draft 4 fixes 26–31 and draft 5 fixes 33–35 from `_plan/verify-report.md`. Finding 36 and the KPI card scrollbars of finding 32 are fixed in the code; the rest of finding 32 (one-month Trends bars, the "PermanentJobError" text) is open.
- Not yet replayed: the production stack, backup and restore, and the screens listed under "Not tested" in the report.
