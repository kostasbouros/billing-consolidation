# 0016. Categories users make, beside the match result

- Status: accepted (2026-12-25: the owner approved the design)
- Date: 2026-12-25

## Context
A rule tested only the 3DT company, and put a device in one of five categories fixed in the code. The owner
asked that users create categories themselves, and write rules on other fields, such as the customer or the
product. For a rule on a whole customer, the owner decided that it reaches all the customer's devices unless
the rule says otherwise, and that the match result is kept. The design is
`docs/superpowers/specs/2026-12-25-own-rule-categories-design.md`.

## Decision
We will record a user's category beside the outcome, not instead of it.

- **Rules.** A rule holds conditions that must all match, on the 3DT company, customer, product, 3DT service,
  unit group, tags or unit status, and for own categories also the AX product. Nothing that identifies a
  person, vehicle or device is offered; a new field is a code change. Rules saved before stay as they are.
- **Order.** Own categories are applied last, after matching, the built-in rules, vehicle matching and the
  inactive check. The first category in the list with a matching rule wins, so a device has one at most.
- **Outcome.** A device with a match, a built-in category, an ended line or "Inactive, not billed" keeps its
  outcome and gets the category. An Unexplained or AX only device becomes `own_category`, one outcome for all
  own categories. A rule can be limited to devices without a match, which reaches only those two.
- **Figures.** 3DT devices, Matched and Match % never change because of an own category. Unexplained, AX only,
  the customer's gap and "active, not billed" fall by the devices that moved.
- **Cases.** No case opens for a moved device. An older open case stays until a person closes it.
- **Versions.** Each version of the rules keeps its categories and their order. A new name shows everywhere,
  past months included. A deleted category that a version or run used is hidden, and past months keep it.
- **Privacy.** A category's name can hold a customer's name. It is not written to logs or the audit log and is
  not sent to the AI provider.

## Consequences
- A category's total overlaps with Matched, so the two cannot be added up; the screens say so.
- With no own category, every golden value stays the same. The engine version is 3.
- Migrations 0020 and 0021 add columns and tables and rewrite nothing. 0021 cannot be undone while a rule or a
  result uses an own category. 0022 adds the category to the Power BI views as last columns.
- Category is a dashboard breakdown and filter (ADR 0012). Connections and subscriptions cannot use it, because
  they count AX lines, not devices.
- The workbook gets one sheet and two columns, always last; earlier columns keep their names and order.
- Published months do not change until they are run and published again, oldest first.

## Addendum (2026-12-25): Excel and sorting
The owner decided that "Inactive, not billed" devices are not a figure of the By category sheet: it has no column
for them and Total leaves them out. Device detail and the Devices screen still list them. Excel and CSV files mark a
deleted category "(deleted)", as the screens do. A widget split by category is sorted by the names of the language on
screen, ignoring accents and capitals; the web app sends that language with the widget.

## Addendum (2026-12-26): serial numbers
ADR 0019 replaces "nothing that identifies a person, vehicle or device is offered": rules can now test a device's
serial number. SIMs, plates and unit names are still not offered.
