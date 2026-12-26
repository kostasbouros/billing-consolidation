# User guide

For the billing team: what to do each month in the portal. The screens themselves are
described in [the README's web app section](../README.md#the-web-app).

## Who does what

| Role | Can |
|---|---|
| Administrator | everything, including users, roles, settings and the audit log; signs in with an authenticator app |
| Billing manager | opens and deletes months, imports, confirms and removes files, runs, publishes and locks months, works cases, marks devices, edits rules, mappings and distributors, exports |
| Analyst | imports files, starts runs, exports, works cases, marks devices, edits mappings, builds dashboards |
| Viewer | reads published months, builds their own dashboards and sees those shared with them |
| Auditor | reads months, runs, cases, rules, mappings and the audit log; changes nothing |

## Seeing several months at once

- **Trends** has the headline numbers of every month and compares two months.
- On your own dashboard, a widget made with the builder (if it is turned on) can show the last 3 to 24
  months: **Edit → Add widget → Unexplained · Last 12 months**, or set **Months** on any widget. Pick
  a customer or product under **Filter**, or split by it. A click on a figure opens that month's devices.
- **Growth or loss:** in the same panel, set **Growth or loss** to compare each month with the month
  before or with the same month a year before, in value and in %. **Years** adds the last 2, 3 or 5 years;
  each year is its last loaded month. "—" means there is nothing to compare with. For growth by product,
  choose **Add widget → Connections by product · … · Growth or loss**.
- **Comparing with last year** needs a file of last year: the confirmed AX agreements file of its last
  month is enough for connections and subscriptions, without a run.
- **Split by** and **Filter by another column** offer every column of the files that does not identify a
  person, vehicle or device, such as network provider or vehicle make, and the year, quarter or month of a date.
- **Edit → Add widget → Ask the AI** (if it is turned on): type what you want to see, for example
  "unexplained devices of ALPHA for the last 6 months" or "growth per year, month and product". Tick the proposed widgets you want and add
  them, then Save. What you type is sent to the AI provider; the portal's data is not.
- Devices are counted in **published** months only, so publish each month you want to see. Connections and
  subscriptions need only the month's confirmed agreements file.

## Every month

1. **Get the files:** every 3DTracking invoice of the month (one per reseller), the AX
   agreements export (with every sheet) and the unit listing. Save an `.xls` as `.xlsx` first.
2. **Imports:** open the month, then drop all the files on it. Wait until each one shows
   *Ready for review*. If the portal has distributors, choose whose file each invoice and unit listing is
   before you send it, or later in the month's files; an AX file has none. If one shows *Needs columns*, choose *Match columns* and say which column
   holds each item; the portal remembers it for the next file with the same headings.
3. **Review each file:** check the row counts against last month and read the issues. A
   warning is information; an error means the file was refused, and it says why. Confirm each
   file, or all of them with *Confirm all*. A run uses only confirmed files, so check that none is
   still waiting. A month can have several files of each kind: a row that is in two is taken from
   the newer one, and the rest are kept. To take a file out completely, *Remove* it. If the
   wrong columns were matched, choose *Change columns* before you confirm.
4. **Start the run**, then open **Reconciliation** and check the headline numbers. If they look
   wrong, fix the inputs and run again. Only published runs count.
5. **Publish** and confirm. The month's unexplained devices then become cases, or join the cases already open
   for them. A device that is *Inactive, not billed* (AX does not bill it and the unit listing says
   Inactive) needs nothing from you: it gets no case, an old case closes by itself, and no figure
   counts it. To see these devices, choose that **Outcome** on **Devices**.
6. **Work the cases** on **Cases**. Each case shows the device's company and unit name, what each file said, and where to fix it. Assign them, add notes and resolve each one with a reason
   (billed in AX, not billable, terminated, duplicate, other). A case stays open across months
   until someone resolves it, or its device becomes *Inactive, not billed*. To mark many devices at once, for example a whole company, use
   **Devices**: filter, *Select all*, then choose a product, a status or both.
7. **Map new companies** under **Rules & mappings → Mappings**, so that next month's run rolls
   their devices up to the right AX customer.
   To group devices yourself, for example a whole customer, add a category and a rule under
   **Rules & mappings → Rules**, then run and publish the month again. Dashboard widgets can be split or
   filtered by **Category**, and the Excel workbook has a **By category** sheet.
   To explain the devices of another region, give each distributor a region under **Administration →
   Distributors**, and write a rule on **Region (of the distributor)** that applies to *Only 3DT devices
   without a match*. They leave Unexplained and open no case.
   For certain devices, a rule can test the **Serial number**: how it starts, or whether it is in a list you
   paste.
   If you use distributors, **Distributor** works the same way on Devices, Customers, dashboards and in the
   workbook (**By distributor**).
   Run and publish older months again too, oldest first, before you compare a category or a distributor
   between months.
8. **Export** the workbook for the month if it is needed outside the portal.
9. **Lock** the month once it is final. A locked month refuses new files, runs and publishing.
   Only an Administrator can unlock it.

## Good to know

- To find one device, type any part of its ID in the **Device** box on **Devices**, **Cases** or a
  customer's details. Click a column header to sort a list; click it again to reverse.
- Files and rows that name people are deleted after 24 months, counted in whole months. The
  monthly headline numbers stay, so the trend chart keeps its history.
- A file that was already imported is refused. A file that failed or was removed can be uploaded
  again.
- A Billing manager or Administrator can **remove** a file or **delete a month** on Imports. The runs
  that used the file go with it, and it can't be undone. Cases and their notes stay and show *Waiting
  for new data* until the month is published again. A locked month must be unlocked first.
- A list of customer invoices can't be used, because it has no device column. Export the AX
  agreements instead.
- Every change is in the audit log: who made it, when and from where. Note text and customer
  names are never copied there.
- If you forget your password, ask an Administrator for a set-password link. The portal sends
  no e-mail.
