# Region of a distributor: design

Status: approved by the owner on 2026-12-26. Decision record: `docs/decisions/0018-region-of-a-distributor.md`.

## Context
A device of another region (for example Cyprus) that is on the 3DT invoice but not in AX is Unexplained today
and opens a review case, even when its region explains it. The portal's only region is a Greece/International
tag guessed per invoice. No rule can test it, and it never affects an outcome.

The owner wants the region of a company or device to decide its outcome.

**What the owner decided (2026-12-26)**
- Region follows the distributor. Each distributor gets one, typed on the Distributors list.
- Rules can test it. The outcome is a category users name, through the existing own categories (ADR 0016).
- A rule gets a third choice, "Only 3DT devices without a match", so AX only devices stay visible.
- The old Greece/International tag stays, shown as "Invoice region".

## What people see
```
Administration > Distributors          Rules
  G4S Greece   Region: Greece            Category "Billed in Cyprus"
  Partner A    Region: Cyprus            Applies to: Only 3DT devices without a match
  Partner B    Region: Cyprus            Region  is  Cyprus

Device of Partner B, on invoice, not in AX:  Unexplained -> Billed in Cyprus, no case
Device of Partner B, in AX, not on invoice:  AX only (unchanged)
Device of Partner B, matched:                Matched (unchanged)
```
The existing preview on the Rules screen shows what would move before it is saved.

## Behaviour
- A device takes its distributor exactly as in ADR 0017, then that distributor's region. With no distributor,
  or a distributor with no region, a region condition does not match. Nothing is guessed.
- Region is optional text, up to 100 characters. Rules ignore its capitals, accents and extra spaces.
- 3DT devices, Matched and Match % do not change. Unexplained and the customer's gap fall by the devices moved.
- "Only 3DT devices without a match" reaches Unexplained devices only: not AX only, not Active units on neither side.
- A changed region counts from the next run. Published months must be run and published again, oldest first.
  Cases already open stay open until a person closes them (ADR 0016).
- No golden value changes. The engine version goes from 3 to 4.

## Approaches considered
1. **Region on the distributor, tested by rules (chosen).** One rule covers a region and its future distributors.
2. Distributor as the rule field, with no region. Smaller, but needs a rule for every distributor.
3. A fixed "Other region" outcome. Changes the workbook, KPIs and golden values, and is the same for every region.

## Not included
- Region as a dashboard split or filter, or as a column in Devices, exports or Power BI. Category and Distributor
  already show there, and a new breakdown needs the owner's approval (ADR 0012).
- A region per company, limiting matches to one region, and any region taken from a file.

