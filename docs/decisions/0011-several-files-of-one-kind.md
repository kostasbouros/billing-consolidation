# 0011. Several files of one kind in a month: a newer file updates the rows it shares

- Status: accepted (2026-12-24: the owner asked for it)
- Date: 2026-12-24

## Context
3DTracking sends one invoice per reseller, eight in November 2026, while the AX export holds
everything in one file. The engine could add invoices together, but once one was confirmed the
screen offered only "Confirm and replace" for the next. November was published with one invoice of
eight, so 2,243 billed devices were missing from its 3DT side. The owner asked that any kind of file
can be uploaded several times, "updating the row if it exists from a previous file".

## Decision
- Any number of files of each kind may be confirmed for a month. The run reads them all.
- A row that is in two files is taken from the newer one. A row that only one has is kept.
- Newer means uploaded later. For a unit listing it means the later report date.
- The same row is: for a 3DT invoice, the invoice number, device (the unit name if there is none)
  and service; for AX, Συμφωνία and Αρ.Γρ.; for a unit listing, the identifier.
- Rows are put together when a run reads them (`app/db/engine_inputs.py`), and the Connections
  dashboard does the same. The stored rows of a file never change, so a run can be explained by its
  files, and removing the newer file (ADR 0009) brings the older rows back.
- Inside one file nothing changes: two sheets of one AX file still keep the first copy of a line.
- `recon_run.unit_batch_ids` (migration 0018) holds every unit listing of a run; `unit_batch_id`
  stays as the newest.
- "Confirm and replace" leaves the screen. "Confirm all" confirms every file that is ready, and the
  month says how many still wait. `POST /imports/{id}/supersede` stays in the API.

## Consequences
- A row that is missing from a newer file is **not** taken as deleted. A unit taken off the platform
  stays in the month while an older listing has it. To count only the newest file, remove the older.
- Months published with only some of their invoices must be run and published again.
- Two different AX files, or an AX file of another month sent by mistake, are now added together
  without a question; the review says that the month already has a file of that kind.
