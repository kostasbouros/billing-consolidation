# Proposed table of contents

Four parts, as the skill asks. Each chapter lists the inventory rows it draws on (F = feature, §n = inventory section). Audience assumptions are in the open questions.

## Part 1. Installation (reader: IT administrator)

1. What you need (§1): server, Docker, DNS and certificate, ports, approval status of the host
2. Try it on one machine (development stack): `.env`, `docker compose up --build`, first sign-in, health check
3. Install on a server (production stack): `.env` values, TLS, `compose.prod.yml`, first Administrator, create staff accounts
4. Optional parts: AI summary (F23), folder import (F10), Power BI views (F24)
5. Check the install worked (health, sign-in, authenticator set-up, a test upload with fixtures)
6. Upgrade (§5)

## Part 2. Features (reader: anyone deciding what the portal does)

1. What the portal does: three sources in, one reconciliation out
2. The month cycle in one picture: open, import, confirm, run, publish, work cases, lock
3. Roles and who can do what (permission matrix, §2 and permissions.py)
4. Imports and confirmation (F5-F10)
5. Reconciliation results: outcomes, tabs, customers, devices (F14-F16)
6. Trends and comparing months (F17)
7. Dashboards and widgets (F19)
8. Review cases (F20)
9. Rules and customer mappings (F21, F22)
10. Exports (F18) and Power BI (F24)
11. AI summary (F23)
12. What the portal keeps, for how long, and the audit trail (F28, F29)

## Part 3. User guide (reader: billing team: Billing manager, Analyst; short sections for Viewer and Auditor)

1. Sign in, language, theme, change password, forgotten password (F1, F3, F4)
2. Finding your way: menu, month picker, links that keep filters, keyboard keys
3. Every month, step by step
   1. Open the month
   2. Upload the three files
   3. Read the import preview and issues
   4. Confirm, or confirm and replace
   5. Start a run and check headline numbers
   6. Publish
   7. Work the cases
   8. Map new companies
   9. Export
   10. Lock
4. Reading the results (Reconciliation tabs, Customers, Devices drawer)
5. Building and sharing a dashboard
6. Rules: preview before saving (Billing manager)
7. As a Viewer: what you see
8. As an Auditor: what you see
9. Messages and what to do (§6)

## Part 4. Administration (reader: Administrator)

1. Two-factor sign-in: set-up, recovery codes, losing the authenticator (F2)
2. Users: add, roles, deactivate, set-password links (F25)
3. Roles reference (F26)
4. Settings reference (§4b)
5. Audit log: what is recorded, how to read it (F28)
6. Environment reference (§4a)
7. Backups, restore drill, restore, point-in-time recovery
8. Logs, health, retention
9. Sign-in lockout and how to lift it
10. Troubleshooting (messages §6 that need an admin)
11. Appendix: command reference, glossary of outcomes (matched_id, matched_vehicle, unexplained, ...)
