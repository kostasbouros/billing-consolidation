# Own rule categories, and rules on any allowed field

- Status: approved by the owner on 2026-12-25
- Date: 2026-12-25
- For: the owner, to approve; then whoever builds it

## Why
Today a rule tests only the 3DT company, and puts a device in one of five categories fixed in the
code. Users should be able to group and explain devices themselves, for example everything of
customer G4S Kenya Limited, without a code change.

## Goals
- Create, rename, reorder and delete rule categories on screen.
- Create, edit and delete rules with one or more conditions, each on a field the user picks.
- Put a whole customer in a category while its match results stay visible.

## Not goals
- New fields added on screen. Users pick from a list; a new field is a code change.
- Conditions on anything that identifies a person, vehicle or device.
- "Or" inside a rule. Two rules in the same category do that.
- Euro figures (ADR 0001).

## It has failed if
- Match % changes because of a user's category.
- A published month changes without being run and published again.
- An existing rule gives a different result than before.

## Decided by the owner (2026-12-25)
1. A rule reaches **all devices** that meet its conditions, unless the rule says otherwise.
2. The match result is kept. The category is recorded beside it.

## Approaches
| | What it means | Trade-off |
|---|---|---|
| **A. Category beside the match result (chosen)** | Matched devices stay Matched and also carry the category | Match % stays true; category totals overlap with Matched |
| B. Category replaces the match result | Each device is in one place only | Match % falls, and a later mismatch is hidden |

## What a user sees
On **Rules & mappings**, a Categories list sits above the rules:

```
Categories                                              [Add category]
  Built in: Disregarded, Routes, Template, Standby, Invoiced once
  1  G4S Group / Όμιλος G4S       2 rules   [Rename] [Up] [Down] [Delete]
  2  Demo units / Μονάδες demo    1 rule    [Rename] [Up] [Down] [Delete]

Rule                                                        [Add rule]
  Category    [G4S Group v]
  Applies to  (o) All devices   ( ) Only devices without a match
  Conditions, all must match                           [Add condition]
    [Customer v]  [is v]        [G4S Kenya Limited      ]  [Remove]
    [Product  v]  [contains v]  [...                    ]  [Remove]
  From [month]   To [month]   Note [          ]
```

- The value box suggests values from the month chosen for the preview; any text may be typed.
- Categories and rules are one draft: preview, then **Save as new version**, as today.
- The preview shows outcome changes, headline figures and, new, devices per category before and
  after. Matched devices don't change outcome, so they would otherwise not show.
- `rules:edit` may change them and `rules:read` may see them, as today.

## Rules
**Fields**

| Field | Read from |
|---|---|
| 3DT company | the 3DT invoice |
| Customer | the name shown on Customers: the AX name; for a device with no AX line, the AX customer its company belongs to; otherwise the 3DT company |
| Product | the unit listing, as on dashboards |
| AX product | the device's active charged AX lines |
| 3DT service | the 3DT invoice |
| Unit group, tags, unit status | the unit listing |

- A device can have several services or AX products; one that matches is enough.
- An empty value never matches.

**Comparisons:** is, contains, starts with. They ignore letter case, accents and extra spaces. A
fourth, "pattern", works on the 3DT company only and behaves exactly as today, so existing rules
are not rewritten.

**Built-in categories**
- Routes, Template, Standby and Invoiced once can use the same fields. They keep their place in the
  order of work and reach only 3DT devices without a match; "Applies to" is not offered.
- Disregarded stays an exact 3DT company name. Its lines are dropped before any other rule, so no
  category sees them.

## What a category does to a device
Own categories are applied last, after matching, the built-in rules, vehicle matching and the
inactive check. The first category in the list with a matching rule wins, so a device has one at
most.

| Match result | All devices | Only devices without a match |
|---|---|---|
| Matched by ID or vehicle | keeps it, gets the category | not reached |
| Routes, Template, Standby, Invoiced once | keeps it, gets the category | not reached |
| Ended line still invoiced | keeps it, gets the category | not reached |
| Inactive, not billed | keeps it, gets the category | not reached |
| Unexplained | becomes **Own category** | becomes **Own category** |
| AX only | becomes **Own category** | becomes **Own category** |

"Own category" is one new outcome for all of a user's categories. The category itself is stored
separately, with its name.

**Figures**
- 3DT devices, Matched and match % never change because of an own category.
- Unexplained, AX only and the customer's gap fall by the devices that moved.
- A category's total is the number of rows Devices lists for it, whatever their outcome. Screens say
  that it overlaps with Matched.
- A moved device is no longer marked as a probable swap.

**Cases**
- No case is opened for a moved device.
- Republishing a month removes a case that only that month's replaced run opened and nobody touched,
  as today. Any other open case stays until a person closes it, as happens with Standby today.

**Active units check:** a unit that is neither invoiced nor billed, and that meets a rule, is listed
under its category, as the built-in rules already do. The "active, not billed" figure falls with it.

## Versions, renaming and deleting
- The order of categories changes results, so each saved version keeps its list in order. An old run
  can still be explained.
- Names are given in Greek and English. A rename shows everywhere, past months included.
- A category that still has rules can't be deleted; its rules go or move first.
- Deleting one that a saved version or a run has used hides it from new rules, and past months keep
  showing it. One never used is removed.

## Where it appears
- **Devices:** a Category column and filter. **Device drawer:** the category beside the match result.
- **Customers and Trends:** an Own category count.
- **Dashboards:** Category as a split and filter for device measures. Approving this document
  approves that breakdown (ADR 0012).
- **Excel:** `own_category` with the other outcomes, a last `category` column in Device detail, and
  a By category sheet with totals per outcome. Existing headers stay.
- **Power BI:** `device_month` gets a category number, and a new view holds the names.

## Constraints
- The engine stays pure Python, and its version goes to 3.
- New migrations only. Old rule versions are read as they are, never rewritten.
- With no own category, every golden value is unchanged. Expected values for the new behaviour are
  worked out by hand from the fixtures and shown to the owner before the commit.
- Dashboard speed targets stay: 1 s, and 2 s with a split.
- Category names, like patterns, stay out of logs and the audit log, and are not sent to the AI
  provider, because a name can hold a customer's name.
- No new dependency.

## Delivery: three pull requests
1. Fields and conditions, for the built-in categories.
2. Own categories: engine, storage, preview, Devices, Customers, Trends.
3. Dashboards, Excel and Power BI.

Each brings its tests, texts in both languages, changelog, user guide and manual. An ADR (0016)
comes with the second.

## Left to the builder
Table and column names, how conditions are stored, the API's shape, the outcome's colour, and the
exact layout within the sketch above.
