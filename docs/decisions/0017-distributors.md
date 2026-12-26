# 0017. The distributor of a 3DTracking file

- Status: accepted (2026-12-26: the owner approved the plan)
- Date: 2026-12-26

## Context
3DTracking is a white-label platform. G4S (Greece) is the main distributor and has sub-distributors, each with
its own companies, units and devices. The portal did not record whose a device is: it had only the invoice
number, the 3DT company and a Greece/International tag guessed from the invoice number. The owner asked to
choose the distributor of each 3DTracking file and to apply it to all its companies, units and devices, and
confirmed that the AX agreements file holds the invoiced units of every distributor.

## Decision
We will let a person say whose each 3DTracking file is, and work out each device's distributor in the run.

- **The list** is kept by Administrators and Billing managers (`distributors:edit`). Names are unique, ignoring
  capitals and extra spaces. A new name shows everywhere, past months included. One that a file or a run
  uses is hidden, not deleted, and adding its name again brings it back. No names are in the code.
- **A file** has one distributor or none, chosen at upload or later by anyone who may upload, until the month is
  locked. An AX file never has one. It is optional, because one unit listing may cover several distributors.
- **A device** gets, in each run, the first that applies:
  1. the distributor of the invoice file its invoice number comes from;
  2. the distributor of the unit listing file its unit row comes from;
  3. the distributor of its 3DT company, if all the company's invoiced devices of the month have the same one;
  4. the distributor of its AX customer, if all the customer's devices that got one by 1 to 3 have the same one;
  5. otherwise none.
- **Nothing is guessed.** A company or customer under two distributors passes on neither.
- **Matching does not change.** Every distributor's devices are matched against the same AX data. Outcomes,
  cases, the Greece/International tag, every figure and golden value, and the engine version stay the same. A
  company with the same name under two distributors is still one company in matching.
- **Privacy.** A distributor's name can be a company's name, so the audit log records changes by id only.

- **Where it shows.** Devices, the device drawer, Customers, Active-units check, the exports and Power BI, always
  as the last column of a file or view. Distributor is an approved breakdown and filter of the device measures
  (ADR 0012; the owner approved it with the plan), not of connections and subscriptions, which count AX lines. A
  filter holds the id, and the name is looked up. The AI provider gets no distributor's name except one that a
  person types.

## Consequences
- Migration 0023 adds a table and three columns that may be empty, and rewrites nothing. Migration 0024 adds the
  distributor to the Power BI views.
- The result is stored with the run. A change on a file counts from the next run, so months already published
  must be run and published again, oldest first.
- An AX customer with no 3DT device that month stays without a distributor.
- Folder import has no person to ask, so its files arrive without one and it is set in the month's file list.
