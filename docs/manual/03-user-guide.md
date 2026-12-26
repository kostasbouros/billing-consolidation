# Part 3. User guide

For the billing team. Button and menu names are quoted in English. The portal opens in Greek: to follow this guide word for word, choose English under Language, at the top right of the sign-in page (section 3.1). Screenshots come from a test copy of the portal with made-up data and English chosen.

## 3.1 Sign in and set up your view

1. Open the portal address and enter your e-mail and password. To change the language first, use **Language** at the top right. The menu is also on the pages for the sign-in code, setting up the authenticator app and setting a password. ![Sign-in page, with the Language menu](img/A-01-sign-in.jpg)
2. **Administrators** are then asked for a code from their authenticator app, or one recovery code.
3. **Language and theme:** once signed in, open the account menu (your name, top right) to choose Greek, English or a language your Administrator added, and the system, light or dark theme. Both choices are remembered in this browser. ![The portal in Greek](img/U-03-greek.jpg) The same menu has **Sign out**. ![Account menu](img/U-02-account-menu.jpg)
4. **Forgotten or changed password:** the screens have no change-password option. Ask an Administrator for a set-password link. The portal sends no e-mail. The link works once and for 24 hours. ![Set-password page](img/U-01-set-password.jpg)
5. **Too many wrong passwords:** after 5 wrong tries in 15 minutes the account refuses every sign-in, with the same answer as a wrong password. After 20 failures from one address you see "Too many attempts. Try again in N minutes." Both lift by themselves as the failures age out. ![Wrong password (a locked account gives the same answer)](img/U-40-wrong-password.jpg)
6. **Session length:** a session lasts 8 hours from sign-in, however much you use it. Then sign in again.

## 3.2 Finding your way

- The **menu** on the left shows only what your role may open, plus the dashboards grouped as own, shared with you, ready-made and default. The « button collapses it. On a narrow screen the menu starts closed; » opens it over the page. ![Menu and default dashboard, Billing manager](img/U-04-billing-manager-dashboard.jpg) ![Menu and default dashboard, Viewer](img/U-05-viewer-default-dashboard.jpg)
- The **month picker** at the top of the analysis screens lists each month's published run. Roles that start runs also see finished runs not yet published, marked "not published". ![Month picker with a run not yet published](img/U-16-period-not-published.jpg)
- **Links keep your view.** The screen, month, run and filters are in the address, so you can send a link and the other person lands on the same view, if their role allows it. A wrong part of a link (a month like `2026-13`, or a run you cannot see) is dropped or replaced by the default month.
- **Keys:** `j` and `k` move the selected row, `Enter` opens it, `Esc` closes the drawer. `Tab` also reaches each row's first cell, and `Enter` there opens the row. On Devices, `End` and `Home` jump to the last and first row. The keys do nothing while you type in a box. ![j selects a row](img/F-04a-keyboard-select.jpg) ![Enter opens it](img/F-04b-keyboard-open.jpg)
- **Times** are shown in Athens time, except the audit log, which is in UTC.

## 3.3 Every month

Roles: a Billing manager does every step. An Analyst uploads to a month a Billing manager has opened, starts runs, works cases, maps companies and exports, but cannot open or delete a month, confirm or remove a file, publish or lock. Locking (step 9) is done through the API for now.

### Step 1. Get the files

Collect every 3DTracking invoice of the month (one per reseller), the AX agreements export (with every sheet) and the unit listing. Save an `.xls` as `.xlsx` first.

### Step 2. Open the month and upload

1. Go to **Imports**. Choose the month at the top, or open a new one (it suggests the month after the newest). ![Imports before a month is open](img/U-06-imports-no-month.jpg) ![A month just opened](img/U-07-month-opened.jpg)
2. Drop the files on the dropzone, or click it to choose them. They are listed as *Ready to send* and nothing is uploaded yet. Choose **Send N files** (N is the number listed). Each file is then sent on its own: a refused file shows the reason and the others still go.
3. For a CSV, choose its AX business line (41 monitoring, 49 subscriptions), or leave "Not an AX file". ![Files chosen, ready to send](img/U-08-files-ready-to-send.jpg)
4. If **Distributor** is shown, choose whose file each invoice and unit listing is. Leave *No distributor* for an AX file, or for a unit listing that covers several distributors.
5. Watch each file go through its stages until it shows *Ready for review*. ![Files waiting to be read](img/U-09a-waiting-to-be-read.jpg) ![Files ready for review](img/U-09b-ready-for-review.jpg)

**If a file shows *Needs columns*,** the portal does not recognise its headings. Tell it which column holds what:

1. Choose **Match columns** beside the file. ![A file that needs its columns matched](img/U-49-needs-columns.jpg)
2. Check **This file is a** and **Headings are in row**. The portal fills in what it can.
3. For each needed item, choose the column of your file. Beside it you see how sure the portal is (*same name*, *saved match* or *please check*), how many rows are filled and up to three example values. ![Match columns](img/U-50-match-columns.jpg)
4. Read any warning, for example that a Device ID column is mostly empty. A warning does not stop you: you may know better.
5. If the file does not give the report's date, enter it in Athens time.
6. Choose **Load file**. It stays off until every needed column is chosen, and one column cannot be used twice.

The portal remembers the match. A later file with the same headings loads by itself. Items under **Optional** may stay empty: they load as blank.

If no column holds a device number, the file cannot be used here. A list of customer invoices is refused for that reason: export the AX agreements instead.

If a file was already imported, you get "was already imported". Find the first import under **The month's files**, on the Imports screen of the month it was sent to. ![A file that was already imported](img/U-11-already-imported.jpg)

### Step 3. Review and confirm each file

1. Open the file from the month's list. ![Import preview](img/U-10-import-preview.jpg)
2. Compare the row counts with last month and read the issues. A warning is information. An error means the file was refused, and the message says why.
3. If the file was read with matched columns, the page says whose match was used and from when. If a column is wrong, choose **Change columns**, correct it and load the file again. This also corrects the remembered match. ![The review of a file whose columns were matched](img/U-51-matched-review.jpg)
4. **Confirm** it. If the month already has a confirmed file of that kind, the page says how the two are put together. ![A second file of one kind](img/U-12-second-file.jpg)
5. To confirm every file that is ready at once, choose **Confirm all N files** above the month's files. ![Several invoices of one month, and Confirm all](img/U-55-confirm-all.jpg)

**Several files of one kind:** 3DTracking sends one invoice per reseller. Upload and confirm them all, and the run counts them together. The same goes for AX files and unit listings. A row that is in two files is taken from the newer one, and all other rows are kept. So a corrected file only has to hold the corrected rows. If rows must go, remove the older file (section 3.12).

**Distributors:** the month's files show the distributor of each invoice and unit listing. Choose another one there at any time until the month is locked. A change counts from the next run. If an invoice has no distributor, the month's status says so. ![Choosing the distributor of a file](img/U-66-file-distributor.jpg)

**Before you start the run,** check that no file still waits: a run uses only confirmed files, and a forgotten invoice makes its devices look as if they were missing from 3DT.

Administrators and Billing managers can also download an uploaded original from the month's import history ("Download" and the file's name). The file holds personal data: keep it on company storage and delete it when you are done.

### Step 4. Start the run

When all three sources show *Ready*, choose **Start run**. ![Three sources ready, Start run](img/U-13-three-sources-ready.jpg) If a source is missing, the message names it ("No ready import of 2026-11 for: ..."). Open **Reconciliation** and check the headline numbers. If they look wrong, fix the inputs and run again. Only published runs count.

### Step 5. Publish

Choose **Publish** on the finished run. The portal asks first: it names the month, the run and the published run it would replace. Choose **Publish** again to go ahead, or **Cancel**. ![Run finished, Publish](img/U-14-run-finished-publish.jpg) ![Publish asks first](img/U-14a-publish-question.jpg) ![Run published](img/U-14b-run-published.jpg) The month's unexplained devices become cases, or join the cases already open for them. Publishing again with another run replaces that month's links.

### Step 6. Work the cases

See section 3.5.

### Step 7. Map new companies

See section 3.7.

### Step 8. Export

On a results screen, choose the region (Greece, International or All) in the **Invoice region** list next to the **Export** button, then choose **Export**. Wait until the download link appears, for example "Download Reconciliation_2026-11_Greece.xlsx (188 rows)", then click it. ![Export: region list and download link](img/U-19-export-and-ai-summary.jpg) The format depends on where you are:

| Screen or tab | File |
|---|---|
| Reconciliation: Products, Services, Probable swaps | the `.xlsx` workbook (all eight sheets) |
| Reconciliation: Unexplained, Active-units check, Overdue billing | a `.csv` of that tab |
| Customers | a `.csv` of the customer list |

The Unexplained file ends with `marked_product` and `marked_status`, set by hand on Devices, `category_name`, your own category, and `distributor_name`. The workbook's sheet **By category** lists your own categories and leaves *Inactive, not billed* devices out, as every other figure does. Files use the English category names; a deleted category reads "(deleted)". The last sheet, **By distributor**, counts the devices of each distributor, with *No distributor* last.

A CSV of the whole device list can be made through the API only.

### Step 9. Lock

Lock the month once it is final. The screens have no Lock button yet. A Billing manager or Administrator locks it through the API, signing in first to get a session cookie:

```sh
API=https://<portal>/api/v1
curl -c jar -H 'Content-Type: application/json' -d '{"email":"you@example.com","password":"..."}' $API/auth/login
curl -b jar -H "X-CSRF-Token: $(awk '$6 == "portal_csrf" {print $7}' jar)" -X POST $API/periods/2026-11/lock
```

An Administrator also sends the current authenticator code after the login line, before the lock or unlock:

```sh
curl -b jar -c jar -H "X-CSRF-Token: $(awk '$6 == "portal_csrf" {print $7}' jar)" \
     -H 'Content-Type: application/json' -d '{"code":"123456"}' $API/auth/totp/verify
```

The month needs a published run. A locked month refuses new files, confirms, runs and publishing, and the Imports screen says "This month is locked: files, runs and publishing are refused". Only an Administrator can unlock it, the same way, with `/unlock`. ![A locked month on Imports](img/U-15-month-locked.jpg)

An Imports screen that is already open keeps showing the old state: reload the page to see the month locked or unlocked.

## 3.4 Reading the results

- **Reconciliation** ![Reconciliation, Products tab](img/U-17-reconciliation-products.jpg) has six tabs, each with its own address. Click a column header to sort. Type in **Filter** to keep matching rows. Active-units check and Overdue billing also filter by finding or kind. ![Reconciliation, Overdue billing tab](img/U-18-overdue-billing.jpg)
- **Customers** ![Customers](img/U-21-customers.jpg): each row shows the customer's name: for an AX customer the billing name from the AX agreements file (`Πελάτης Τιμολόγησης`), with its billing code under **AX code**; otherwise the 3DT company from the invoice. Click a row for its figures and devices; the drawer is titled with the name and code, and its **Device** box finds one of the customer's devices. **Open in Devices** shows them in the grid. ![Customer details](img/U-22-customer-details.jpg)
- **Devices** ![Devices filtered to Unexplained](img/U-23-devices-unexplained.jpg): filters sit at the top. In **Device**, type or paste any part of the device ID and press `Enter`; spaces don't matter. In Customer, Company, Product and Service, type any part of the name and press `Enter`; capitals and accents don't matter. **With no value for** finds devices that have no company, product, service, invoice region, business line, category or distributor, and **Unexplained: company** separates unexplained devices by whether their company is in AX. A filter marked "(exact)" came from a link and matches the whole name. The **Customer** column shows the customer's name, as on Customers; the **Customer** filter still takes the AX code or the 3DT company. Click a column header to sort, and again to reverse; while devices are still loading, the order is applied once all are in. Click a row to see the customer's name and code, the 3DT invoice side, the AX side, the unit listing and the device's months. ![Device details](img/U-24-device-details.jpg) If the device has an open case, the drawer links to it.
- **Mark many devices at once** (Administrator, Billing manager, Analyst), for example every device of one company that is in one file only: ![Devices with 22 devices selected and the bar that marks them](img/U-48-mark-devices.jpg)
  1. On Devices, type the company and press `Enter`. Choose an **Outcome** too if you want only some of its devices.
  2. Press **Select all**, or tick single devices.
  3. Choose a **Product**, a **Status** or both, and add a note if it helps. "Leave as is" changes nothing; "Remove" clears it.
  4. Press **Apply** and confirm. **Undo** appears next to the result, until you leave the page.

  These are labels: the figures do not change. The mark stays with the device in later months, but new devices of the company are not marked. A status also resolves the devices' open cases; if a device is still unexplained when a later month is published, a new case opens. Find marked devices with the **Set by hand** filter.
- **Distributors:** once there is one, choose the **Distributor** on Devices to see its devices. ![Devices of one distributor](img/U-67-devices-distributor.jpg) Customers shows the distributors of each customer's devices and has the same filter, with *No distributor* for customers without one. Active-units check has a column. On a dashboard with the builder on, choose *Distributor* under **Split by** or **Filter**. ![Devices split by distributor](img/U-68-dashboard-distributor.jpg) A month shows distributors once it has been run after you set them on its files.
- **Trends** ![Trends with two months](img/U-26-trends-compare.jpg): KPIs by month, with the source named for each month. Under **Compare two months**, choose the **From** and **To** months. It lists **New unexplained** and **Resolved** devices, and a table of outcomes with **Before**, **After** and **Devices**. A device missing from one month shows as "Not in that run".
- **AI summary** (if switched on): on Reconciliation, roles that start runs choose **Write summary** for a published month. It is written in the language the portal is showing, and it shows the counts it was based on. A summary written before the month was last published is marked as possibly out of date; write a new one. ![AI summary panel with no API key set](img/U-19-export-and-ai-summary.jpg)

## 3.5 Review cases

1. Open **Cases**. The queue shows one state at a time, grouped by assignee. **Company** and **Unit name** come from the newest month the case was seen in (the 3DT company and unit name, or the AX customer and vehicle when the invoice has none), so you can find a case without opening it. Type any part of a device ID in **Device** to find its case; if this state has none, choose **Search all states**. Click a column header to sort the cases inside each assignee's group. ![Cases queue](img/U-32-cases.jpg)
2. Tick cases to assign them, or to resolve them with a reason, up to 500 at once. If one of them cannot make the change, nothing is changed. ![Resolving a case: choose a reason](img/U-34a-resolve-reason.jpg) ![Case resolved, with a note](img/U-34b-case-resolved.jpg)
3. Click a case for its drawer. Under the title are the device's company and unit name. **Where to fix it** says which file is most likely wrong: a company that is an AX customer but has no AX line with this serial (add or correct the line in AX, or check the IMEI in 3DT after a swap); a company that is not an AX customer (check **Mappings**, or set the customer up in AX); a serial that AX has only on lines it does not charge (check in AX why); and an inactive unit or one missing from the unit listing (check it in 3DT). If the device is now *Inactive, not billed*, the drawer says that no follow-up is needed, and the case has been closed for you. Below it, the 3DT invoice, AX and unit listing blocks show what each file said in that month, the same as on Devices. A customer case is titled with the customer's name and code. Then come the months, notes and history. Add a note (type it, then **Add note**), choose an **Assignee**, or change the **State** and choose **Save**. To resolve, choose *Resolved* as the State (or *Approved exception*, for a device you accept as it is), then a **Reason**: Billed in AX, Not billable, Terminated, Duplicate or Other. **Save** stays off until a reason is chosen. ![Case details](img/U-33-case-details.jpg)

If a month's results were removed (section 3.12), its cases stay with their notes and show *Waiting for new data*. When the month is published again, a device that is still unexplained keeps its case, a case nobody worked on and no longer needed goes, and a case someone worked on stays open for you to close. ![A case waiting for new data](img/U-54-case-waiting.jpg)

Auditors see the queue and drawer but have no work controls. ![Auditor's menu](img/U-39-auditor-menu.jpg)

## 3.6 Dashboards

1. Open **Dashboards**. Your default opens; your own, shared and ready-made dashboards are listed in the menu under it. The widgets show the month chosen at the top. If one says "This widget could not load.", choose its **Retry**; the others are not affected. ![Default dashboard](img/U-05-viewer-default-dashboard.jpg)
2. **Click through:** a KPI card, bar segment, customer row, matrix row or matrix count opens Devices with the same filters. "3DT invoiced devices", "Matched" and a vehicle match open the devices on the 3DT invoice only, which is what they count. No figure includes *Inactive, not billed* devices, not even "All devices"; to see those, choose that **Outcome** on Devices.
3. **Edit** your own dashboard, or the default (it saves as your own copy; an Administrator's save changes the default for everyone). Add a widget. Drag it to move it, and drag its edge or corner to resize it. Click it, or ⚙, to open its settings at the side; ⧉ duplicates it and ✕ removes it. With the keyboard, press Tab to reach a widget: the arrow keys move it, and Shift with an arrow resizes it. **Undo** and **Redo** go through your changes. Then **Save**; leaving without saving asks first. ![Dashboard in edit mode](img/U-28-dashboard-edit.jpg) ![Widget settings](img/U-29-widget-settings.jpg)
   - **With the builder on:** choose **Add widget**, then a ready-made widget or **Build your own**. ![Add widget: ready-made widgets and Build your own](img/U-56-widget-gallery.jpg) In the panel choose **What to count**, **Split by**, **Months** (this month, or the last 3 to 24), **Years**, **Growth or loss**, any **Filter** and **Show as**. **Split by** also lists the columns of the AX agreements, the 3DT unit listing and the 3DT invoice; to filter by one, choose it under **Filter by another column**. The dashboard shows each change at once. ![Building a widget](img/U-57-widget-builder.jpg) Search a customer, company, product or service by name. A choice that is not possible stays in the list with the reason. Close the panel with Esc and choose **Save**.
   - **With the AI on too:** choose **Add widget**, then **Ask the AI**. Type what you want to see, for example "unexplained devices of ALPHA for the last 6 months, and by product" or "growth or loss per year, month and product", and choose **Ask**. After a short wait, read each proposed widget and why it was chosen. If a name fits several customers, choose the right one. Untick what you do not want, choose **Add … to the dashboard**, and then **Save**. **Undo** takes them all back at once. ![A proposal of the AI](img/U-60-ask-ai.jpg)
4. If someone else saved first, your changes stay on screen until you choose **Reload**. ![Someone else saved the dashboard first](img/U-31-dashboard-conflict.jpg)
5. **New dashboard** starts an empty one, and **Rename** renames your own. **Copy** any dashboard you can see. On your own dashboard, choose **Share** (the button is only there) and pick a person or a role under **Share with**, then **Add**; they can view but not change it. ![Share dialog](img/U-30-share-dialog.jpg) **Delete** your own, or **Reset to the default** to drop your copy of it. Delete and Reset ask first. The default and the ready-made dashboards cannot be shared; copy them first.
6. The **ready-made** dashboards are Sales, Support, Implementation, Management and Connections. Click a card's title to open the list it counts; section 2.6 explains each card. Section 3.9 shows how to take a list with you.
7. The **Connections** dashboard shows connections and subscriptions by product, and B2B and B2C connections month by month. To fill in an earlier month, a Billing manager opens it on **Imports**, uploads its AX agreements file and chooses **Confirm**. No invoice, unit listing or run is needed. Section 2.6 explains the figures.

## 3.7 Rules and mappings

**Mappings** (Analyst, Billing manager) ![Mappings](img/U-38-mappings.jpg): the list shows the latest published month's 3DT companies without an AX customer, each with its best suggestion picked. Tick the ones to confirm, or clear a confirmed mapping. A mapping affects later runs' customer roll-up, never an existing run.

**Rules** (Billing manager edits; Analyst and Auditor read) ![Rules](img/U-35-rules.jpg):

1. Add, change or remove rules. A rule has a category and one or more conditions, which must all match:
   - Pick the **field**: 3DT company, customer, product, 3DT service, unit group, tags, unit status, region of the distributor or serial number. Customer is the name shown on Customers.
   - Pick the **comparison**: is, contains or starts with. Capitals, accents and extra spaces don't matter. "Matches pattern" is for the 3DT company only, and needs a regular expression.
   - Type the **value**, or pick one of those suggested from the month in **Preview on**.
   - **Add condition** narrows the rule: customer *is* Example Transport and product *contains* SFM. For "either, or", add a second rule in the same category.
   - Months and a note are folded: choose **Every month** to set them.
   - A disregarded company is always one exact 3DT company name; accents and spaces must match.
2. Choose a published month in **Preview on**, then **Preview** (it stays off until a month is chosen). It lists the devices that would move and the headline numbers now and with the rules. ![Rules preview](img/U-36-rules-preview.jpg)
3. While the rules differ from the saved version the page shows **Unsaved changes**, and leaving it asks first.
4. **Save as new version** stays off until the rules as they now stand have been previewed ("Preview the rules as they are now before saving."). Describe the change in **What changed** and save; this creates the next version.
5. If another version was saved meanwhile, the save is refused with "Someone saved a newer version. Reload the rules and make the change again." The message appears at the top of the Rules page, not next to the button, so scroll up if nothing seems to happen. Reload and redo your change. ![A newer rules version was saved](img/U-37-rules-stale.jpg)

Older versions can be opened read-only.

**Your own categories** (Billing manager), for example one for a whole customer:

1. Under **Categories**, choose **Add category** and type its Greek and English names.
2. Choose **Add rule**. In **Category** pick your category, and in **Applies to** pick *All devices*, *Only devices without a match* (Unexplained and AX only), or *Only 3DT devices without a match* (Unexplained; AX only devices stay as they are).
3. Set the condition, for example customer *is* Example Transport. An own category can also test the AX product. ![A rule for an own category](img/U-64-own-category-rule.jpg)
4. **Preview**. *Devices per category* counts every device the category reaches, matched ones included. The figures above it show how many leave Unexplained and AX only.
5. Save, then run and publish each month you want changed, oldest first.

**A category for a region,** for example for units that another country bills:

1. Under **Administration → Distributors**, give each distributor of the region the same region, such as *Cyprus*. The month's files must have their distributor.
2. Under **Rules & mappings → Rules**, add the category, then a rule with **Applies to** *Only 3DT devices without a match* and the condition **Region (of the distributor)** *is* Cyprus. ![A rule on a region](img/U-69-region-rule.jpg)
3. **Preview**, save, run and publish. The region's devices that are on the 3DT invoice but not in AX leave Unexplained and open no case. Matched and AX only devices stay as they are. A device without a distributor, or whose distributor has no region, is not reached.

**A rule for certain serial numbers,** for example a list of devices from an email:

1. Pick the **field**. *Serial number (3DT or AX)* finds the device on either side. *3DT serial number* needs it on the 3DT invoice. *AX serial number* needs an AX line charged in that month, and is offered for your own categories only. For devices on both sides, add a 3DT and an AX condition to the same rule.
2. Pick the **comparison**. *Starts with* suits a family of devices. *Is one of* takes a list: paste up to 1,000 serial numbers, one per line or separated by commas or ";". ![A rule on a list of serial numbers](img/U-70-serial-rule.jpg)
3. Check the count under the box. If it is lower than expected, the serials were probably separated by spaces only, or some are in the list twice.
4. **Preview**, save, run and publish as above.

If the portal says a serial number was shortened by Excel, format the column as text in Excel and copy it again; a number like 3.56938E+14 has lost its last digits. Serial numbers stay in the older versions of the rules, which everyone who can open Rules can read.

A case that was open before stays open until someone closes it.

To see its devices, choose the **Category** on Devices. ![Devices of an own category](img/U-65-own-category-devices.jpg) **Up** and **Down** change the order; if two categories have a matching rule, the higher one wins. To rename one, type over its name: the new name also shows in past months. To delete one, first remove its rules or move them to another category. Past months that used it keep showing it. On a dashboard with the builder on, choose *Category* under **Split by** or **Filter**; it appears once you have a category.

## 3.8 If you are a Viewer

You see the dashboards and the published months, and nothing else. Reconciliation, Customers, Devices and Trends show published runs only. You can build, copy and share your own dashboards. If you open a link to an unpublished run, you get the default month instead. ![Reconciliation as Viewer: no Export, no Write summary](img/U-41-viewer-reconciliation.jpg)

## 3.9 If you have the Operations role

This role is for sales, support, implementation and management. You see what a Viewer sees, and you can also copy and download the lists behind the cards. Administrator, Billing manager and Analyst can do this too.

1. In the menu, under **Ready-made**, open your team's dashboard. Check the month at the top. ![The Support dashboard, opened by a user with the Operations role](img/U-43-support-dashboard.jpg)
2. Click a card's title. The list opens with as many rows as the card says.
3. Narrow the list with the filters if you need to. **Show all devices** leaves the list and shows every device.
4. Take the list with you:
   - **Copy** puts the rows on the clipboard, ready to paste into a spreadsheet.
   - **Download Excel** builds a file. Click the link that appears next to the button; it names the file and its number of rows. ![A list behind a card, with its Excel file ready](img/U-46-list-download.jpg)
5. Make the correction in 3DTracking or AX. The portal changes nothing there. The cards show the result once the next month is published.

If Download Excel is greyed out, a typed filter is narrowing the list on screen only. Clear it first: the file follows the drop-down filters, but not typed ones.

> **Personal data.** The lists can hold customer names, plates and SIM numbers. Keep a file only as long as you need it. Each Excel download is recorded in the audit log; copying is not.

## 3.10 If you are an Auditor

You can read months, runs, cases, rules, mappings, roles and the audit log, and change nothing. Your menu has Imports and Rules & mappings (read only), and Administration with Roles and Audit log. The audit log is in UTC and names people by number ("User 5"); an Administrator can tell you who a number is.

## 3.11 Messages and what to do

| You see | What it means | What to do |
|---|---|---|
| Period YYYY-MM is not open; open it first | The month does not exist yet | Open the month on Imports |
| Period YYYY-MM is locked; This month is locked; files can't be added; This month is locked: files, runs and publishing are refused | The month is final | Ask an Administrator to unlock it (through the API) if a change is truly needed |
| Only .xlsx and .csv files can be imported (save an .xls as .xlsx) | Wrong file type | Save as .xlsx |
| `<file>`: larger than N MB | The file is over the upload limit | Ask an Administrator about the `upload_max_mb` setting |
| `<file>` was already imported | The same file is already in use | Find the first import under **The month's files**, in the month it was sent to |
| `<a>` is the same file as `<b>` | Two identical files in one upload | Upload one |
| N invoices have no distributor | Nobody has said whose they are | Choose it under **The month's files**, then run again |
| This distributor is not on the list any more | It was removed meanwhile | Reload the page and choose another |
| An AX file holds the devices of every distributor | You set a distributor on an AX file | Nothing: it has none |
| Needs columns | The portal does not recognise the file's headings | Choose **Match columns** (step 2) |
| Not found in the file: ... | Needed columns are missing or have other names | Match them by hand, or export the file again with them |
| This is a list of customer invoices. It has no device column, ... | The wrong report was exported | Export the AX agreements and send that file |
| Only an import that waits for columns or review can be matched | The file is already confirmed | Upload a corrected file, or remove it and upload it again |
| Period YYYY-MM is locked; an Administrator must unlock it first | You tried to remove a file or delete a locked month | Ask an Administrator to unlock it |
| An import, A run or An export of this month is still at work. Wait for it, then try again | Something is being read, run or exported | Wait a minute, then try again |
| No ready import of YYYY-MM for: ... | A source is missing or not confirmed | Upload or confirm it |
| A run of YYYY-MM is already queued or running | One run per month at a time | Wait for it to finish |
| The run has no results; it is queued/running/failed | Results are not ready | Wait, or run again if it failed |
| The import has not been loaded yet | The worker is still reading it | Wait and reopen |
| Only a ready import can be superseded | You can replace only a confirmed file | Confirm the new one first |
| The export is not ready / the export file is no longer kept | Still building, or past retention | Wait, or export again |
| The AI summary is off on this server / YYYY-MM has no published run / A summary is being written | Summary preconditions | Ask an Administrator, publish first, or wait |
| The last attempt failed: PermanentJobError: no Anthropic API key is set (ANTHROPIC_API_KEY) | The server has no AI key | Ask an Administrator |
| This link is wrong, already used or expired. Ask an administrator for a new one. | The set-password link was used or is over 24 hours old | Ask for a new one |
| You can't change / delete this dashboard | You do not own it | Copy it |
| Copy it first: a default can't be shared | Defaults cannot be shared | Copy it, then share the copy |
| Clear the text filter to download the list. | A typed filter narrows the list on screen; the file would hold more rows | Clear the typed filters, then download |
| Already shared with them | A share exists | None |
| Preview the rules as they are now before saving. | Save stays off until the current rules are previewed | Choose Preview |
| The rules changed since this preview. Preview again. | You edited after previewing | Preview again |
| Someone saved a newer version. Reload the rules and make the change again. | Another person saved first | Reload and redo |
| Too many attempts. Try again in N minutes. | Too many failed sign-ins from this address | Wait |
| That code is wrong. Check the clock on your phone, then try the newest code. | Wrong authenticator code (Administrators) | Check the phone's clock; after 5 wrong codes the code step locks for 15 minutes |
| Cannot reach the API. Check that it is running, then reload the page. | The server is down or unreachable | Reload later; tell IT if it persists |
| The change was not saved. Try again. | A save failed | Try again |

The server's wording for the 404 "not found" responses is generic ("not found"), so a run you cannot see looks the same as one that does not exist.

## 3.12 Remove a file or delete a month

For a Billing manager or Administrator. Both are done on **Imports**, at once, and **cannot be undone**.

**Remove a file**

1. Find it under **The month's files** and choose **Remove**.
2. Read what will go. A run is built from its files, so every run that used the file goes with it. If one was published, the month has no results until you run and publish it again.
3. Choose **Remove**, or **Cancel**. ![The question before a file is removed](img/U-52-remove-file.jpg)

You can upload the same file again later. If an older file has the same rows, the next run takes them from that one.

**Delete a month**

1. Choose the month, then **Delete month** beside it.
2. Read what will go: files, runs, exported files and the month's figures on Trends.
3. Type the month as shown, for example `2026-11`, then choose **Delete**. ![The question before a month is deleted](img/U-53-delete-month.jpg)

| | Remove a file | Delete a month |
|---|---|---|
| The file and its rows | gone | all gone |
| Runs that used it, their results and exports | gone | all gone |
| The month's trend figures and AI summary | gone if its published run goes | gone |
| Review cases, notes and history | stay | stay |
| Products and statuses set by hand | stay | stay |
| Mappings, rules, dashboards, audit log | stay | stay |

**What is not deleted:** the nightly backups, files people have already downloaded, and the folder import's own `processed/` folder. The audit log keeps the file's name.

**When it is refused:** the month is locked (an Administrator must unlock it first), or an import, a run or an export is still at work.
