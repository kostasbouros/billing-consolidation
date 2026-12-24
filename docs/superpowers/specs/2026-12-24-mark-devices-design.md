# Marking many devices at once: short design

Approved by the owner on 24 December 2026 ("keep the product as a label only, build it"). People
often know what a device that is in one file only really is. They can now say so for many at once.

## What is built
- **Devices** gets tick boxes, and "Select all" for every device the filters find, up to 5,000.
- A bar sets a **product**, a **status** or both, with an optional note, after a confirmation.
  **Undo** takes the last change back.
- **Product** is picked from the products in the confirmed AX files, so spellings do not multiply.
- **Status** is one of the case reasons. Choosing one also resolves the device's open case, if any.
- A **Set by hand** column and filter; the device's drawer shows who set it, when, and the note, and
  says so when AX names another product. The devices CSV and the KPI lists get two columns for it.
- People with `cases:work` set marks. Everyone who sees the device sees its product and status; the
  note and the name need `cases:read`. The audit log records counts, never the devices or the note.

## Rules
- **A label only.** No outcome, KPI, product table or export count changes: the device stays
  Unexplained until AX bills it. AX's own product is never overwritten.
- A mark belongs to the device, so it stays for later months. New devices of the company get none.
- Publishing a later month still opens a new case for a device that is still unexplained, as before.
- Undo is refused once a device in the change was marked again or its case was changed.
- Retention deletes the marks of devices that are in no kept run.

## Approaches
1. Append-only marks per device, the newest one counts (chosen): undo is deleting the last change, and
   what was there before shows again.
2. One row per device, overwritten: simpler to read, but undo would need a second copy.
3. Put the product on the review case: no new table, but only unexplained devices have a case, and a
   case ends while the label should stay.
