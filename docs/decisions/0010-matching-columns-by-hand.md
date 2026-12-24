# 0010. Matching columns: a person decides, the portal remembers

- Status: accepted (2026-12-24: the owner approved the plan)
- Date: 2026-12-24

## Context
A file was refused if one heading, the heading row or the date in its title differed, even when the
column was never used. Each new export format needed a code change.

## Decision
- Only the columns that affect results are required. A missing optional column loads as blank, with
  the warning `column_missing`.
- A file is recognised in this order: all headings exact; all headings the same but for case,
  accents and spaces; a saved match whose headings are all present, newest first; the required
  headings alone. Otherwise it waits as "Needs columns" (`needs_mapping`).
- A saved match comes before "the required headings alone". Otherwise an optional column that a
  person had matched under another name would be left blank the next time.
- No guess is loaded without a person. Suggestions are marked "same name", "saved match" or "please
  check". Checks on the values warn; they do not block.
- A match is saved only after its file has loaded. A new match for the same headings takes the old
  one's place, and so does a correction of a file that was read with a saved match.
- Whoever may upload may match. Confirming stays with the Billing manager and Administrator.
- Euro and personal columns on any source's `dropped` list are never offered (ADR 0001). The page
  shows up to 3 example values, read from the stored file each time. They are never saved, logged or
  audited. Saved matches hold headings only.
- A report date may be `01/10/2026 01:17` or `01 Oct 2026 01:17`; if there is none, the person gives
  it in Athens time. A blank "Last Data Elapsed" is worked out from the report date and "Last data
  received".
- An invoice sheet not named after a month takes the month chosen at upload, and the `End Utc` check
  still applies.

## Consequences
- A wrong match can load wrong data. The review page says whose match was used, "Change columns"
  corrects it before confirming, and removing (ADR 0009) corrects it after.
- A list of customer invoices has no device column, so it is refused with a message that asks for
  the AX agreements export. It is recognised by its headings, so an unusual one may show "Needs
  columns" instead.
- There is no page to manage saved matches.
