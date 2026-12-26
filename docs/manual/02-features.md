# Part 2. Features

What the portal does and who may do it.

## 2.1 What the portal does

Each month G4S Mobility receives three files: the 3DTracking **invoice**, the AX **agreements** export and the **unit listing**. The portal reads all three, matches every device across them and tells you which devices are billed, which are not and which cannot be explained. The result is one *run* per month. Once published, a run is the month's official answer.

Devices are matched on a key: the IMEI or serial number with spaces removed and in upper case. IMEI, serial, SIM and identifier columns are always read as text, so leading zeros survive.

## 2.2 The month cycle

1. **Open** the month.
2. **Import** the three files and wait until each is *Ready for review*.
3. **Confirm** each file.
4. **Run** the reconciliation and check the headline numbers.
5. **Publish** the run. Unexplained devices become review cases.
6. **Work the cases** and map new companies.
7. **Export** if needed.
8. **Lock** the month when final. Locking and unlocking are done through the API for now; the screens only show that a month is locked.

## 2.3 Roles

| Role | In short |
|---|---|
| Administrator | Everything, including users, settings and the audit log. Signs in with an authenticator app |
| Billing manager | Opens and deletes months, imports, confirms, removes and downloads files, runs, publishes, locks, works cases, edits rules and mappings, exports; reads roles and settings |
| Analyst | Uploads to an open month, matches columns, starts runs, exports, works cases, edits mappings, reads rules, builds dashboards. Cannot open or delete a month, confirm or remove a file, publish or lock |
| Viewer | Reads published months and builds their own dashboards |
| Operations | A Viewer who may also copy and download the lists behind the KPI cards. For sales, support, implementation and management |
| Auditor | Reads months, runs, cases, rules, mappings, roles and the audit log. Changes nothing |

Who can open which screen:

| Screen | Admin | Billing mgr | Analyst | Viewer, Operations | Auditor |
|---|---|---|---|---|---|
| Dashboards | yes | yes | yes | yes | yes (read) |
| Reconciliation, Customers, Devices, Trends | yes | yes | yes | published runs | published runs |
| Devices: set a product or status by hand | yes | yes | yes | no | no |
| Cases | yes | yes | yes | no | read |
| Imports | yes | yes | yes | no | read |
| Rules & mappings | yes | yes | yes | no | read |
| Administration: Users | yes | no | no | no | no |
| Administration: Roles | yes | read | no | no | read |
| Administration: Settings | yes | read | no | no | no |
| Administration: Distributors | yes | yes | no | no | no |
| Administration: Audit log | yes | no | no | no | yes |

Viewer, Operations and Auditor see published runs only. An unpublished run is "not found" to them. Roles are seeded in the database, and the screens cannot edit them.

## 2.4 Imports

- **Formats:** `.xlsx` and `.csv`. `.xls` is refused; save it as `.xlsx`. CSV may be UTF-8 or Windows-1253, separated by `,`, `;` or tab.
- **AX files:** read every sheet, and de-duplicate on agreement and line number. An AX CSV needs its business line at upload: 41 (monitoring) or 49 (subscriptions).
- **Invoice CSV:** takes its month from the period you choose, and most of its `End Utc` dates must fall in it.
- **Same file twice:** refused (matched by SHA-256, so renaming the file makes no difference).
- **Stages:** waiting to be read, being checked, needs columns, ready for review, or failed. A preview shows counts, rows per sheet, issues by sheet, row and column, and the change from last month.
- **Warnings and errors:** a warning is information; an error means the file was refused and says why.
- **Other headings:** the portal needs only the columns that affect results. If it cannot find them, the file shows *Needs columns* and anyone who may upload can match them by hand (Part 3, step 2). The match is remembered for later files with the same headings. Columns with euro amounts or personal details the portal does not use are never offered.
- **Customer invoices:** a list of customer invoices is refused, because it has no device column. The message asks for the AX agreements export instead.
- **Removing:** Administrators and Billing managers can remove a file or delete a whole month. The runs that used it go too; review cases stay (Part 3, section 3.12).
- **Several files of one kind:** a month can have any number of 3DT invoices (3DTracking sends one per reseller), AX files and unit listings, and a run reads them all. A row that is in two files is taken from the newer one; a row that only one has is kept. Newer means uploaded later, but for a unit listing the later report date. The same row means: the same invoice number, device and service on an invoice; the same Συμφωνία and Αρ.Γρ. in AX; the same identifier in a unit listing.
- **Distributor:** 3DTracking serves several distributors. Each invoice and unit listing can have one, chosen at upload or later in the month's files. An AX file has none, because it holds the units of every distributor. Each run stores the distributor of every device: that of its invoice file, else of its unit listing, else the one that all invoiced devices of its 3DT company share, else the one that all devices of its AX customer share. A company or customer under two distributors passes on neither. No match or figure changes. A distributor can also have a region, which rules can test. Once there is a distributor, you see it on Devices, Customers, the Active-units check, dashboards and in the files.
- **Rows missing from a newer file stay.** To count only the newest file, remove the older one.
- **Locked months** refuse uploads, column matching, confirms, removals, runs and publishing.
- **Size limit:** setting `upload_max_mb`, default 50 MB.
- **Original files:** Administrators and Billing managers can download an uploaded original from the month's import history. It holds personal data.

## 2.5 Runs and results

A run uses every confirmed file of the month. Only one run per month can be queued or running at a time. Publishing makes a run official and un-publishes the month's earlier one. A run's integrity check must pass before it can be published.

Results screens:

- **Reconciliation:** six tabs: Products, Services, Unexplained, Active-units check, Overdue billing and Probable swaps. Click a header to sort. Type in Filter to keep matching rows.
- **Customers:** one row per customer and side, largest gap first, with a flag filter. Each row is named from the file that names it: an AX customer by its billing name in the AX agreements file, with the billing code in its own column; any other by its 3DT company. The device lists show the same name in their Customer column. The customers CSV and the "customers with a gap" list carry a `customer_name` column. A drawer shows its figures and devices, and "Open in Devices" jumps to the device grid.
- **Devices:** every device of the run; more rows load as you scroll. Filters are kept in the address; typed ones match any part of a name. A row opens a drawer with the 3DT invoice side, the AX side, the unit listing and the device's months.
- **Set by hand:** on Devices, an Administrator, Billing manager or Analyst can tick devices, or select all that the filters find (up to 5,000), and give them a product, a status or both. These are labels: no figure changes and an unexplained device stays Unexplained. Products come from the confirmed AX files; if AX later names another product, AX counts and the drawer says so. A status also resolves the device's open case. The last change can be undone. Everyone who sees the device sees its product and status; the note and who set it are for those who can read cases. Two columns in the devices CSV and in the KPI lists carry them; the monthly workbook does not.
- **Trends:** headline KPIs month by month, and a comparison of two months showing devices that moved between outcomes.

The match percentage is matched devices (by identifier or by vehicle) on the 3DT side divided by all 3DT devices. "Matched" means the same on every dashboard, chart and table; a month from the old history file that has no vehicle figure shows a gap. In the Power BI view `period_kpi`, `matched` counts matches by identifier only and `name_matched` those by vehicle, so add the two.

## 2.6 Dashboards

Everyone sees the default dashboard and those shared with them or with their role. Administrator, Billing manager, Analyst, Viewer and Operations also create, copy and share their own; the Auditor only reads. There are ten widget types. A widget's number equals the device grid's with the same filters, and clicking a KPI card, bar segment, customer row or matrix row opens Devices with those filters. Saving the default creates your own copy; reset drops it. An Administrator is the exception: saving the default changes it for everyone. Saves are versioned: if someone else saved first, you are asked to reload.

![A dashboard with the seven widget types it can hold besides the three connections tables](img/F-02-seven-widgets.jpg)

![The Unexplained card opens Devices with 22 devices, the card's number](img/F-03-kpi-to-devices.jpg)

### Building a widget

Where the administrator has turned the builder on (`DASHBOARD_BUILDER`), a widget can show any of 17 approved numbers, such as Unexplained, Match %, AX only or Connections. Most can be split by customer, company, product, service, invoice region, business line, unit status, outcome, distributor or your own category, filtered by the same, and shown as a number, bars or a table. There are no formulas: only the owner approves a new number.

- The number, its parts and the link **View these devices** always agree. **(blank)** is the devices with no value; **Other** adds up the values that are not listed and cannot be opened.
- A device can have several services or business lines, so those parts can add up to more than the total; the widget says so.
- **How is this counted?** under the number gives its definition.

**Months** shows a number for the last 3, 6, 12 or 24 months instead of one: bars or a table, or, with a split, a table with the months across. Each figure opens that month's devices.

- Every month is counted from its **published** run, so files that were uploaded but not run and published are not in it. A month without a published run shows a dash, never 0.
- The months are not added up, because the same device is in several.
- **Connections** and **Subscriptions** are counted from a month's confirmed agreements file, so they need no run.

**Growth or loss** adds to each month its change in value and in %, against the month before or the same month a year before. **Years** adds the last 2, 3 or 5 years. ![Growth or loss of connections by product, by month and year](img/U-61-growth.jpg)

- A year is its last loaded month, never a sum, and is compared with the last loaded month of the year before. The widget names both.
- A dash means that the month has no data, or that there is nothing to compare it with. After a figure of 0 the change in value shows, and its % is a dash. Match % changes in points.
- Growth in devices is only as complete as the files: a month run without all its invoices shows a fall that did not happen.

**Splits by a column of the files.** Besides the eight splits above, a number can be split or filtered by any column of the three files that does not identify a person, a vehicle or a device: network provider, billing frequency, customer sector, vehicle make, tracker model, 3DT invoice number and others. A date, such as Service start, is split by its year, quarter or month. ![Devices by network provider and connections by the year they started](img/U-62-columns.jpg)

- A device has the values of its own rows in the month's files. One with several AX lines can be in several parts, so the parts can add up to more than the total; the widget says so.
- **(blank)** is the devices with no value, or with no row in that file.

**Ask the AI** proposes widgets from a request in your own words, where the administrator has turned on both the builder and the AI. ![A proposal of the AI](img/U-60-ask-ai.jpg)

- It chooses only among the approved numbers, their splits and filters, months, years and growth or loss, up to 8 widgets a time. It gives no figures: the portal counts them, as for any other widget.
- The portal checks every proposed widget. What cannot be shown, such as euro amounts, is listed with the reason.
- The text you type is sent to the AI provider, customer names included. No data of the portal is sent. The text is deleted after 2 days.
- Each person can ask 20 times in 24 hours.
- Customers with a gap, Overdue AX lines, Active units not billed and Open cases have no months.

![Widgets over several months](img/U-59-months.jpg)

![A dashboard made with the builder](img/U-58-built-dashboard.jpg)

### Ready-made dashboards

Five **ready-made** dashboards, one per team and one for connections, are in everyone's menu. Nobody can change, share or delete them. Every role except Auditor can use **Copy** to make a version of its own. The new cards can also be added to your own dashboards.

| Dashboard | Question it answers | Cards |
|---|---|---|
| Sales | Which customers are billed wrongly or late? | Overdue AX lines, Customers with a gap, New unexplained |
| Support | Which devices and cases need chasing? | Unexplained and silent, Unexplained for 2+ months, Open cases |
| Implementation | Which installations or swaps are not in the billing yet? | Probable swaps, New unexplained, Active units not billed |
| Management | Is billing getting cleaner? | Match %, New unexplained, Customers with a gap, Open cases |

![The Sales dashboard](img/U-42-sales-dashboard.jpg)

![The Support dashboard](img/U-43-support-dashboard.jpg)

![The Implementation dashboard](img/U-44-implementation-dashboard.jpg)

![The Management dashboard](img/U-45-management-dashboard.jpg)

What the cards count:

| Card | What it counts | Clicking it opens |
|---|---|---|
| Match % | Matched 3DT devices, by ID or by vehicle, divided by all 3DT devices | The devices that are not matched |
| New unexplained | Devices unexplained this month but not in the previous published month. The second line counts those **resolved** since then, or gone from the invoice | The new devices; the second line opens the resolved ones |
| Unexplained for 2+ months | Devices unexplained this month and in the previous published month | Those devices |
| Unexplained and silent | Unexplained units with no data for more than `silent_unit_days` (90 unless changed in Settings) | Those devices |
| Overdue AX lines | AX charge lines whose next invoice is overdue | Overdue billing |
| Customers with a gap | Customers where 3DT or AX bills more, or where both bill the same number of different units | Those customers |
| Open cases | Cases that are Open or Investigating today, and how many are past their due date | Cases (not for Viewer or Operations) |
| Probable swaps | Devices that look like a changed unit, not a missing one | Those devices |

Below its number a card shows the change from the previous published month, with the word "better" or "worse" as well as a colour. Three things to know:

- With one published month there is nothing to compare with, so the card shows a dash (—).
- New unexplained and Unexplained for 2+ months are themselves a comparison of two months. Their change appears once three months are published.
- Open cases always shows today's cases, whatever month is chosen at the top.

### The Connections dashboard

It holds three tables, counted from the AX agreements file. A **connection** is a unique Job Number. A **subscription** is one line of the file. Every line counts, charged or not, ended or not.

![The Connections dashboard. The months before November are made up for this picture](img/U-47-connections-dashboard.jpg)

| Table | What it shows |
|---|---|
| Connections and subscriptions by product | Devices on the 3DT invoice (by the unit listing's Product Info), AX connections, the difference, subscriptions, and how many of them are on sheets 49 and 41 |
| B2B connections per month | January to the month on screen, for every product except WITH U CAR and WITH U MOTO |
| B2C connections per month | The same for WITH U CAR and WITH U MOTO |

- **New** is a Job Number that is in this month's file and not in the month before's. **Disconnected** is the reverse, so a connection that has ended counts until its Job Number leaves the file.
- **Churn** is disconnected divided by closing. In the Total row it is the year's disconnected divided by the first opening.
- To fill in an earlier month, open it, upload its AX agreements file and confirm it. It needs no invoice, unit listing or run. December of the year before is needed to compare January.
- A dash (—) means that month, or the one before it, has no confirmed agreements file.
- Euro figures, ACS, Public Projects and the reasons for disconnection are not shown, because the three imported files don't hold them.

## 2.7 Review cases

Publishing a month opens a case for each unexplained device, or adds the month to the case the device already has. A case stays open across months until someone resolves it, with one exception. A device that is on the 3DT invoice, is not billed in AX and is Inactive in the unit listing gets the outcome **Inactive, not billed**: it opens no case, publishing closes its open case as Not billable, and no figure counts it. "3DT invoiced devices" is therefore lower than the number of devices on the invoice; the workbook's Summary says by how many. Publishing a month again opens no second case for a device whose case for that month is already closed, or that is Inactive, not billed in a newer published month. A case is Open, Investigating, Resolved or Approved exception. Closing it, as resolved or as an approved exception, needs a reason: billed in AX, not billable, terminated, duplicate or other. Cases carry notes, a history of state changes, an assignee, and bulk actions (up to 500 at once). Each case shows its subject as the newest published month saw it: a device's 3DT company and unit name in the list, and in the drawer what the 3DT invoice, AX and the unit listing said, with a line on where to fix it (from the unexplained group and unit status). A customer case shows the customer's name. A case opened by hand reads the published run of the month it was opened in. If a month's results are removed, its cases stay and show *Waiting for new data* until the month is published again. Setting a status by hand on Devices also resolves the devices' open cases, up to 5,000 at once (section 2.5).

![A device that is Inactive, not billed](img/U-63-inactive-not-billed.jpg)

## 2.8 Rules and mappings

- **Rules:** a rule puts devices in a category by one or more conditions on the 3DT company, customer, product, 3DT service, unit group, tags, unit status, region of the distributor or serial number. A serial number can also be tested against a pasted list. Classification rules are versioned. Edit them, preview them on a published month (devices that would move, headline numbers now and with the rules), then save with a note. A save is refused if another version was saved meanwhile. The next run uses the latest version; published runs never change.
- **Own categories:** besides the five built-in categories (Disregarded company, Invoiced through routes, Template, Standby, Invoiced once), a Billing manager or Administrator can create others, with a Greek and an English name. Rules can test the region of the device's distributor; those of an own category can also test the AX product, and reach all devices that meet them, only those without a match, or only the 3DT devices without a match, which leaves AX only devices as they are. An own category sits beside the match result:
  - A matched device stays matched and also shows the category, so Match % never changes. Devices with a built-in category, an ended line or *Inactive, not billed* keep their outcome too.
  - An Unexplained or AX only device gets the outcome **Own category**, and no new case opens for it. A case already open stays until someone closes it.
  - A device has one own category at most: the first in the list with a matching rule.
  - A category's total can include matched devices, so don't add it to Matched.
- **Mappings:** 3DT companies with no AX customer are listed with suggestions. A confirmed mapping puts the company's devices under that AX customer in later runs' customer roll-up. It never changes a device's outcome or a published run.

## 2.9 Exports and Power BI

Exports are built by the worker. You choose the invoice region (Greece, the default; International; or All). The format follows the screen: Products, Services and Probable swaps give the `.xlsx` workbook with eight sheets; Unexplained, Active-units check, Overdue billing and Customers give a `.csv` (UTF-8 with a byte-order mark) of that view. A CSV of the device list is available through the API only (`view: devices`). Text that starts with `=`, `+`, `-` or `@` gets a leading apostrophe so a spreadsheet cannot run it. The device CSVs and the lists behind the KPI cards end with `marked_product` and `marked_status`, for what was set by hand, `category_name`, your own category, and `distributor_name`; the Active-units check file has only the last two, and the Customers file ends with `distributor_names`. The workbook does not have the two marks, but has the category and the distributor in Device detail and a sheet **By category**, with each category's devices by outcome. That sheet leaves *Inactive, not billed* devices out, as every other figure does, so its total can be lower than the list on Devices, which still shows them. A deleted category reads "(deleted)". A device with a category is never Unexplained or AX only, so those numbers are always 0 for a category. The last sheet, **By distributor**, counts every device in the figures once: its rows add up to All devices, with *No distributor* last. Three workbook columns the engine does not produce stay empty: `3dT active hours`, `grp` and the per-customer `ax_vehicles_without_serial`. The list behind a KPI card has its own **Copy** and **Download Excel** buttons, for every role except Viewer and Auditor. The Excel file holds the rows of that list with the device filters you have on, and each download is recorded in the audit log. Copying is not recorded. Power BI is covered in Part 1, section 1.4.

## 2.10 What is kept, and the audit trail

- **Retention:** once a day the worker deletes months older than `retention_months` (default 24): files, staging rows, runs, exports and closed cases. Marks set by hand go once their device is in no run any more. Headline KPIs stay, so trends keep their history. Open cases are kept. The audit log is untouched.
- **Removing by hand:** a removed file or month is gone at once and cannot be brought back from the screens. Three places keep a copy: the nightly backups, until they are deleted by age; files people have already downloaded; and the folder import's own `processed/` folder. The audit log keeps the removed file's name.
- **Audit log:** every change and sign-in is recorded with who, when, where from, and before and after. A change to many devices is one row with counts, not the devices. IMEIs, note text, rule patterns and company names are never copied into it. The app's database role may add audit rows but never change or delete them.
- **Logs** are JSON lines on standard output and carry no IMEIs, SIMs, plates or customer names at INFO level or above.
- **Not built:** euro figures (Phase 9) and Entra ID sign-in. Sign-in is by e-mail and password, plus an authenticator code for Administrators.
