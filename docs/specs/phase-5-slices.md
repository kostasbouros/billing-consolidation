# Phase 5 slices

The order in which `docs/specs/phase-5.json` is built. Each slice is test-first, one commit (or a
few), and merged by PR once CI is green. The spec holds the acceptance criteria; this file holds
only the order and the decisions taken while slicing.

## Done (merged to main)
1. Permissions and seed; login rate limit and lockout (PR #9).
2. CSRF token on every write (PR #10).
3. CodeQL code scanning in CI (PR #11).
4. Users API (PR #12).
5. One-time set-password links (PR #13).
6. TOTP for administrators: dependency, primitives, enrolment, second sign-in step (PR #14).
7. Audit log: writer, writes, `GET /audit-log`, INSERT-only role (PR #15).
8. Session refresh and the roles read API (PR #16; cookie check fixed in PR #17).
9. Settings API and the permission matrix test (PR #18).
10. `reset_admin` recovery command (PR #19).
11. Screens: two-factor sign-in, authenticator setup, set-password page (PR #20).
12. Screens: Administration section and Users (PR #21), Roles and Settings (PR #23), Audit log
    (PR #24).
13. Compose passes `TOTP_ENCRYPTION_KEY` and `PUBLIC_BASE_URL`; the smoke test starts TOTP setup
    as the seeded administrator (PR #22).
14. Records: ADR 0005 update, README, CHANGELOG, CLAUDE.md, the manual checklist.

Still open: `.env.example` names (`TOTP_ENCRYPTION_KEY`, `PUBLIC_BASE_URL`, `DATABASE_ROLE`;
waiting on the owner's uncommitted edit to that file), CodeQL alert #1, and the owner's manual check
(`phase-5-manual-check.md`).

## Audit log (branch `phase-5-audit`)
Decided 2026-12-22 (owner: "go with your suggestions"):
- A failed login with no matching user is audited with a null actor; the row holds only the
  SHA-256 of the e-mail, never the address.
- The INSERT-only database role is built, in its own commit, last.
- Imports, runs and exports are audited too, not only the actions the spec lists.

Slices:
All four done on the branch.
1. Allow-listed writer `app/db/audit.py`.
2. Wire the writes:
   a. users API and reset links;
   b. sign-in: login success and failure, logout, lockout, TOTP enrol, confirm, second step;
   c. pipeline: period open, lock and unlock; import upload, confirm and supersede; run start
      and publish; export start.
3. `GET /audit-log` (`audit:read`): filters actor, action, entity, date range; cursor pages up
   to 200.
4. INSERT-only role: `portal_app` gets INSERT and SELECT on `audit.audit_log`, no UPDATE or
   DELETE; migrations keep running as the owner role. Built as a NOLOGIN group role the login
   user switches to on connect (`DATABASE_ROLE`); a separate login user per role is left to the
   hosting decision (Phase 8).

## After the audit log
7. Session refresh: `POST /auth/refresh`, 24-hour cap; a password change or deactivation ends
   the user's other sessions.
8. Settings: `GET /settings`, `PATCH /settings/{key}` with ETag and If-Match, typed and
   range-checked per key; lockout thresholds and session TTL read from the table; audited.
9. Roles read API: `GET /roles`, `GET /permissions`.
10. Permission matrix test: every route x every role, hand-written expectations.
11. `python -m app.auth.reset_admin` recovery command (audited).
12. Administration screens in the React app: sign-in second step and lockout message, TOTP
    enrolment, set-password page, Users, Roles, Settings, Audit log; sidebar shows
    Administration only with a matching permission.
13. Records: ADR 0005 update, README examples, CHANGELOG, `.env.example` names
    (`TOTP_ENCRYPTION_KEY`, `PUBLIC_BASE_URL`, the app database role).
14. Owner's manual check on real data (spec `must_have[13]`).
