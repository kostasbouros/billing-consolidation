# Screenshot list

Capture on a stack seeded with the anonymised fixtures in `backend/tests/fixtures/` (never real files: they hold personal data), month 2026-11, language English unless noted (the UI is Greek by default). Run IDs below are placeholders; use the ones your stack creates. Roles: Adm, BM, An, Vw, Au, Op (Operations). Users per role can be made like the e2e script does (`frontend/e2e/support`). I did not run the app, so every URL and element is from code and needs checking at capture time.

Base URL `http://localhost:5173` (dev) or `https://<host>` (production).

| id | part | task | URL | role | actions before capture | element to highlight |
|---|---|---|---|---|---|---|
| I-01 | install | Docker stack running | terminal | n/a | `docker compose up --build` finished | the five services healthy |
| I-02 | install | Health check | `/api/v1/health/ready` | none | none | `{"status":"ready","database":"ok"}` |
| I-03 | install | Edited `.env` (values masked) | editor | n/a | fill the 4 required names, mask values | the 4 names |
| I-04 | install | Production health over TLS | terminal | n/a | `curl -k https://localhost/api/v1/health/ready` | the response |
| A-01 | user | Sign-in page | `/` | none | signed out | e-mail and password fields |
| A-02 | admin | Two-factor set-up | after first Administrator sign-in | Adm | enter e-mail and password | setup key and first-code box |
| A-03 | admin | Recovery codes | same flow | Adm | enter a valid first code | the 8 codes, with the "shown once" text |
| A-04 | admin | Two-factor code step | `/` | Adm | sign out, sign in again | code field |
| U-01 | user | Set-password page | `/set-password#<token>` | none | create link in Admin → Users | the new-password form |
| U-02 | user | Account menu | `#/dashboards` | BM | open menu top right | language, theme, sign-out |
| U-03 | user | Language switch to Greek | `#/dashboards` | BM | choose Greek | whole page |
| U-04 | user | Sidebar, Billing manager | `#/dashboards` | BM | none | menu items |
| U-05 | user | Sidebar, Viewer | `#/dashboards` | Vw | none | shorter menu (no Cases, Imports, Rules) |
| U-06 | user | Empty Imports for a new month | `#/imports?period=2026-11` | BM | fresh database | month bar and dropzone |
| U-07 | user | Open a new month | `#/imports` | BM | click open month | the suggested month |
| U-08 | user | Dropzone with a CSV (AX business line) | `#/imports?period=2026-11` | BM | choose an AX `.csv` | business line selector |
| U-09 | user | Files in stages | `#/imports?period=2026-11` | BM | upload the three fixtures, capture while validating | stage chips |
| U-10 | user | Import preview | `#/imports?period=2026-11` | BM | open a file in "ready for review" | counts, rows per sheet, issues, change from last month |
| U-11 | user | Refused duplicate file | `#/imports?period=2026-11` | BM | upload the same file again | the "was already imported" message |
| U-12 | user | A second file of one kind | `#/imports?period=2026-11` | BM | upload a different file for a source already confirmed | the line on how the two files are put together |
| U-13 | user | Three sources Ready, Start run | `#/imports?period=2026-11` | BM | confirm all three | Start run |
| U-14 | user | Run finished, Publish | `#/imports?period=2026-11` | BM | start the run, wait | Publish button |
| U-14a | user | Publish asks first | `#/imports?period=2026-11` | BM | click Publish on a finished run | the question, Publish and Cancel |
| U-15 | user | Locked month | `#/imports?period=2026-11` | BM | publish, then lock through the API | lock notice, disabled actions |
| U-16 | user | Month picker with "not published" run | `#/reconciliation/products` | BM | have a finished unpublished run | picker list |
| U-17 | user | Reconciliation, products tab | `#/reconciliation/products?period=2026-11` | An | published run | tab bar and table |
| U-18 | user | Reconciliation, overdue tab with filter | `#/reconciliation/overdue?period=2026-12` | An | type in Filter, pick a kind | filter box and kind select |
| U-19 | user | Export dialog | `#/reconciliation/overdue?period=2026-11` | An | click Export | region choice |
| U-20 | user | AI summary panel | `#/reconciliation/products?period=2026-11` | BM | AI on with a key (or capture the "key is missing" message) | the summary and the counts it was based on |
| U-21 | user | Customers list | `#/customers?period=2026-11` | An | none | flag filter, a row with the customer's name and AX code |
| U-22 | user | Customer drawer | `#/customers?period=2026-11` | An | click an AX customer's row | title with name and code, "Open in Devices" |
| U-23 | user | Devices grid, filtered | `#/devices?period=2026-11&outcome=unexplained` | An | open the link | filter bar |
| U-24 | user | Device drawer | `#/devices?period=2026-11&outcome=unexplained` | An | click a row | 3DT, AX, unit listing sides and months |
| U-25 | user | Trends | `#/trends` | An | at least two published months | chart and source table |
| U-26 | user | Compare two months | `#/trends` | An | pick a run to compare | devices that moved |
| U-27 | user | Default dashboard | `#/dashboards` | Vw | none | KPI cards |
| U-28 | user | Dashboard edit mode | `#/dashboards/<id>` | An | copy default, click Edit | widget buttons (settings, duplicate, remove) and the corner to resize |
| U-29 | user | Widget settings | `#/dashboards/<id>` | An | click gear on a KPI card | KPI and filters |
| U-30 | user | Share dialog | `#/dashboards/<id>` | An | click Share | person/role selector |
| U-31 | user | Reload after a conflicting save | `#/dashboards/<id>` | An | save the same dashboard in two browsers | Reload prompt |
| U-32 | user | Cases queue | `#/cases` | An | published month with unexplained devices | state, grouping by assignee, Company and Unit name |
| U-33 | user | Case drawer | `#/cases/<id>` | An | open one case | company and unit, Where to fix it, the three file blocks, months, notes, history, resolve control |
| U-34 | user | Resolve with a reason | `#/cases` | An | tick cases, choose resolve | resolution code list |
| U-35 | user | Rules list | `#/rules` | BM | none | rule rows, version |
| U-36 | user | Rule preview | `#/rules` | BM | change a rule, click Preview | devices-that-move table and the Save button now enabled |
| U-37 | user | Stale rules version | `#/rules` | BM | save in a second browser first | the refusal |
| U-38 | user | Mappings queue | `#/rules/mappings` | An | published month with unmapped company | suggestion and confirm |
| U-39 | user | Auditor view | `#/cases` | Au | none | no work controls |
| U-40 | user | Wrong sign-in, lockout and 429 message | `/` | none | enter 5 wrong passwords | the message |
| U-41 | user | A 404 for an unpublished run as Viewer | `#/reconciliation/products?period=2026-11&run=<unpublished>` | Vw | open link | the replaced-by-default behaviour |
| U-42 | user | Sales dashboard | `#/dashboards/<id>?period=2026-12` | Op | two published months | the ready-made menu, the change from the previous month |
| U-43 | user | Support dashboard | `#/dashboards/<id>?period=2026-12` | Op | two published months | the ready-made menu, the change from the previous month |
| U-44 | user | Implementation dashboard | `#/dashboards/<id>?period=2026-12` | Op | two published months | the ready-made menu, the change from the previous month |
| U-45 | user | Management dashboard | `#/dashboards/<id>?period=2026-12` | Op | two published months | the ready-made menu, the change from the previous month |
| U-46 | user | The list behind a card | `#/devices?period=2026-12&list=silent_unexplained` | Op | click Unexplained and silent, then Download Excel | the list's buttons and the file link |
| U-47 | user | Connections dashboard | `#/dashboards/<id>?period=2026-11` | Op | agreements for December 2025 to November 2026 | the three tables; 1280 × 1200 |
| U-49 | user | A file that needs columns | `#/imports?period=2026-10` | BM | upload a unit listing with renamed headings | Needs columns and Match columns |
| U-50 | user | Match columns | `#/imports?period=2026-10` | BM | click Match columns | the needed columns, how sure, examples |
| U-51 | user | Review of a matched file | `#/imports?period=2026-10` | BM | choose the columns, Load file | who matched the columns, Change columns |
| U-52 | user | Remove a file | `#/imports?period=2026-11` | BM | published month, click Remove on the unit listing | what will go, Remove and Cancel |
| U-53 | user | Delete a month | `#/imports?period=2026-11` | BM | click Delete month | what will go, the box to type the month |
| U-54 | user | A case waiting for new data | `#/cases` | BM | remove the unit listing of a published month, open a case | Waiting for new data |
| U-55 | user | Several invoices of one month, Confirm all | `#/imports?period=2026-11` | BM | upload more invoices, wait until they are read | "Confirm all N files" and how many files wait |
| U-56 | user | Add widget with the builder on | `#/dashboards/<id>` | An | Edit, Add widget | ready-made widgets and Build your own |
| U-57 | user | Building a widget | `#/dashboards/<id>` | An | Unexplained by product, Region Greece | What to count, Split by, Filter, Show as |
| U-58 | features | Dashboard made with the builder | `#/dashboards/<id>` | An | save it | numbers with their parts |
| U-59 | features | Widgets over several months | `#/dashboards/<id>` | An | four published months | bars by month, products by month, a dash for August |
| U-60 | features | A proposal of the AI | `#/dashboards/<id>` | An | Edit, Add widget, Ask the AI, Ask (stand-in answer) | the request, proposed widgets with reasons, a name that was chosen |
| U-61 | features | Growth or loss by product, month and year | `#/dashboards/<id>` | An | five loaded months, a month without data and December of the year before | value, change and % for each month and year |
| U-62 | features | Splits by a column of the files | `#/dashboards/<id>` | An | 3DT invoiced devices by network provider, connections by year of service start | parts, (blank), newest year first |
| U-63 | features | A device that is Inactive, not billed | `#/devices?period=2026-11&outcome=inactive_not_billed` | An | click a row | the outcome, the "No follow-up is needed" line, unit status Inactive |
| F-01 | features | Month cycle (diagram, not a screenshot) | n/a | n/a | draw | n/a |
| F-02 | features | Dashboard with all seven widget types | `#/dashboards/<id>` | BM | build one dashboard with each type | the seven widgets |
| F-03 | features | Click-through from a KPI card to Devices | `#/dashboards` | BM | click a KPI | same filters and same count |
| F-04 | features | Keyboard keys on Devices | `#/devices` | An | press j, then Enter | selected row and open drawer |
| M-01 | admin | Users list | `#/admin/users` | Adm | create a few users | the table |
| M-02 | admin | Add user | `#/admin/users` | Adm | click add | form |
| M-03 | admin | Set-password link | `#/admin/users` | Adm | issue a link | the link and its expiry |
| U-69 | user | A rule on a region | `#/rules?period=2026-11` | BM | category "Billed in Cyprus", rule on Region (of the distributor) | category, applies to, field, value |
| U-70 | user | A rule on a list of serial numbers | `#/rules?period=2026-11` | BM | category "Demo units", four fixture serials, is one of | category, applies to, field, list and its count |
| M-04 | admin | Change roles, deactivate | `#/admin/users` | Adm | open a user | role checkboxes |
| M-05 | admin | Own-roles refusal | `#/admin/users` | Adm | try to change own roles | the message |
| M-06 | admin | Roles page | `#/admin/roles` | Adm | none | role/permission grid |
| M-07 | admin | Settings page | `#/admin/settings` | Adm | none | all nine settings |
| M-08 | admin | Edit a setting, out-of-range error | `#/admin/settings` | Adm | enter `lockout_window_minutes` = 3 | the message |
| M-09 | admin | Settings read-only | `#/admin/settings` | BM | none | no edit controls |
| M-10 | admin | Audit log | `#/admin/audit` | Adm | do a few actions first | rows with before/after, UTC time |
| M-11 | admin | Audit log filtered | `#/admin/audit` | Au | filter by `setting.update` | filter and rows |
| M-12 | admin | Backup run output | terminal | n/a | `deploy/backup.sh` | files created |
| M-13 | admin | Restore drill log line | terminal | n/a | `cat BACKUP_DIR/restore-drills.log` | "passed" line |
| M-14 | admin | Logs | terminal | n/a | `docker compose logs -f api worker` | one JSON object per line |
| M-15 | admin | Reset Administrator | terminal | n/a | `python -m app.auth.reset_admin --email ... --totp` | command and result (use a throwaway user) |
