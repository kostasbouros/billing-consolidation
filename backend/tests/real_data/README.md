# Test data pack: November 2026 source files

Generated 20/12/2026 from the three files uploaded to the project thread. Everything in this folder and in `../fixtures/` is safe to commit: header text, aggregate counts, rule patterns (company names only), and anonymised fixtures.

| Item | Where |
|---|---|
| 1. Header rows | this file, section 1 (also `header_rows.txt`, column-by-column with letters, and `../fixtures/source_headers_2026-11.json`, the owner's machine-readable layout of each file: sheets, header and data rows, every column's header, letter, value types, number format and role; reference only, no test reads it) |
| 2. Rule files | `../../app/recon/default_rules/` |
| 3. Anonymised fixtures | `../fixtures/invoice_3dt.xlsx`, `ax.xlsx`, `unit_listing.xlsx`, `manifest.csv`, `expected_counts.json` |
| 4. Real-file counts | this file, section 4, and `real_counts_2026-11.json` |
| Scripts | `tools/real_counts.py` (counts), `tools/make_fixtures.py` (anonymiser) |

## 1. Header rows

The ΧΡΕΩΣΗ / ΜΗ_ΧΡΕΩΣΗ values are in AX column **S, `Ιδιότητα Γρ.`** (19th column), on both sheets.

Points a parser has to handle:

- AX has **two columns named `Περιγραφή`**: column L (12th, vehicle description) and column R (18th, service description). pandas renames the second to `Περιγραφή.1`. Map by position.
- AX sheets `41` and `49` have identical headers (43 columns, A to AQ), and both sheets are frozen at A2.
- Unit listing: column A is empty on rows 1 to 3. B1:AC1, B2:AC2 and B3:AC3 are merged, **and the export writes the same text into every cell of each merged range** (row 3 holds empty strings). Header row is row 4 and starts with a column called `tag`. `Product Type` values start with a space (`" SFM"`).
- Invoice: `Unit Name`, `IMEI`, `Company` and the text columns carry the number format `0.00` but hold text. IMEI is stored as text, never as a number.
- Unit listing date columns are real Excel datetimes with format `dd/MM/yyyy HH:mm:ss`, except 36 to 38 rows in the first 3,000 where `Last data received` / `Last Valid Point` are text.

## 3DT invoice (`Mobility Invoice_27032.xlsx`)

Sheet `November 2026`

Row 1:
```
Invoice	Unit Name	IMEI	Company	Company Units	Distributor Units	Group Units	Service Name	Service Cost	Address	Cost	Hours (Month)	Active Hours	% Active Time	Active Service Cost	Active Address Cost	Total Cost	Start Utc	End Utc
```

## AX agreements (`12.Συμφωνίες 14-12-2026.xlsx`), sheets in workbook order: `41`, `49`

Sheet `41`

Row 1:
```
Κωδ Σύμβασης	Ομάδα Έργου	Έργο Κωδικός	Έργο Όνομα	Κωδ.Πελ.	Κωδ.Πελ.Τιμ.	Πελάτης Τιμολόγησης	Συμφωνία	Αρ.Γρ.	Job Number	Έναρξη JN	Περιγραφή	Αριθμός οχήματος	SERIAL	SIM	Πάροχος Δικτύου	Υπηρεσία	Περιγραφή	Ιδιότητα Γρ.	Ποσότητα	Τιμή	Έκπτωση Fix	Σύνολο	Περ.Τιμ/σης	Κωδ.Τελ.Τιμ.	Ημ.Τελ.Τιμ.	Διακοπή	Αναβλήθηκε	Έναρξη Υπηρεσίας	Λήξη Υπηρεσίας	Εξ.Μαζ.Συμφ.	Εξ.Μαζ.Έργ.	Υπόλοιπο Πελάτη	Διευθυντής	Διαχειριστής	Υπεύθυνος	Εργαζόμενος	email	email2	STATUS	Γραμμή επιχ/σης	PRODUCT	Trans Type
```

Sheet `49`

Row 1:
```
Κωδ Σύμβασης	Ομάδα Έργου	Έργο Κωδικός	Έργο Όνομα	Κωδ.Πελ.	Κωδ.Πελ.Τιμ.	Πελάτης Τιμολόγησης	Συμφωνία	Αρ.Γρ.	Job Number	Έναρξη JN	Περιγραφή	Αριθμός οχήματος	SERIAL	SIM	Πάροχος Δικτύου	Υπηρεσία	Περιγραφή	Ιδιότητα Γρ.	Ποσότητα	Τιμή	Έκπτωση Fix	Σύνολο	Περ.Τιμ/σης	Κωδ.Τελ.Τιμ.	Ημ.Τελ.Τιμ.	Διακοπή	Αναβλήθηκε	Έναρξη Υπηρεσίας	Λήξη Υπηρεσίας	Εξ.Μαζ.Συμφ.	Εξ.Μαζ.Έργ.	Υπόλοιπο Πελάτη	Διευθυντής	Διαχειριστής	Υπεύθυνος	Εργαζόμενος	email	email2	STATUS	Γραμμή επιχ/σης	PRODUCT	Trans Type
```

## Unit listing (`Mobility Units - 26_11_2026.xlsx`)

Sheet `Sheet`

Row 1:
```
	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02	Mobility Units - Unit Listing Report as at 26/11/2026 11:02
```

Row 2:
```
	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest	(GMT +02:00) Athens, Istanbul, Bucharest
```

Row 3:
```
																												
```

Row 4:
```
tag	Company	Unit Name	Unit Group	Identifier	Last data received	Last Valid Point	Unit SIM	Last Data Elapsed	Tags	Product Type	TCP	test	test2	Make	Model_1712069	Model_1712070	Color	VIN	Product Info	Year	Status	Created Date	Sim Code	Tracker Type	Unit Model	Notes	Date Allocated	Information
```

## 2. Rule files

Checked against every company name on the invoice and in the unit listing. All matches are business accounts, no private individuals:

- Routes: APM TRANSPORT, ARCESE pilot, DTS, EB Road Cargo Sweden AB, EUROHUB PHARMA LOGISTICS ΑΕ, GEORGI Gmbh & Co. KG Transporte, HELLENIC CONTAINER TRANSPORT, Marymantes, TRANSCOM-PHARMA, XPO LOGISTICS.
- Once: ΔΕΔΔΗΕ ΓΕΝΝΗΤΡΙΕΣ.
- Standby: 238 names, all reseller shelf accounts (`WUC#1039`, `MOTOREX#12moto`, `petsas#35`, `nikolakopouloi#11`, ...). `PETSAS` and `NIKOLAKOPOULOI` read like surnames but are reseller shop accounts numbered `#n`.
- Templates: 21 platform templates (`B2B Template FMC130`, `G4S WithU Moto 4G Template v1`, ...).

Files: `invoiced_through_routes.txt`, `invoiced_once.txt` (copied unchanged), `standby_patterns.txt` (STBY_PAT split one pattern per line, original kept in a comment), `templates.txt`, `disregarded_companies.txt` (`G4S`, `G4S DEMO COMPANY` from IGNORE_COS).

Note: there is no company named exactly `G4S` on the November invoice. It exists only in the unit listing, so the "disregard" rule matters for the active-units check, not for the invoice side.

## 3. Fixtures

201 devices, chosen at random within each kind. For each one, every row it has in all three files (both AX sheets) is kept, in the original order. Extra rows with no device ID: all 10 blank-IMEI invoice rows, 8 blank-SERIAL AX ΧΡΕΩΣΗ rows (3 of them are the vehicle partners of 3DT-only devices) and 2 blank-Identifier listing rows.

| Fixture | Rows |
|---|---|
| `invoice_3dt.xlsx`, sheet `November 2026` | 311 |
| `ax.xlsx`, sheet `41` / `49` | 130 / 103 |
| `unit_listing.xlsx`, sheet `Sheet` | 3 title rows + header + 187 |

Every kind on the list is present (counts of devices; one device can carry several kinds, see `manifest.csv`):

| Kind | Devices |
|---|---|
| On the invoice and in AX | 80 |
| Invoice only, no rule | 20 |
| Invoice only, company under a rule (routes 4, template 3, standby 4, once 2) | 13 |
| AX only (charged, not invoiced) | 15 |
| On both AX sheets (picked for this) | 12 (34 in total across the fixture) |
| AX ΧΡΕΩΣΗ line ended before 1/11/2026 | 6 |
| AX ΧΡΕΩΣΗ line ended during November 2026 | 3 |
| G4S (from the listing) / G4S DEMO COMPANY (invoice) | 3 / 2 |
| Blank IMEI row | 10 rows |
| Duplicate Identifier in the listing | 5 (8 in total across the fixture) |
| Inactive unit that is invoiced | 8 |
| Invoiced but not in the listing | 5 |
| Active unit billed nowhere | 8 |
| Serial charged to two AX billing customers | 4 |
| 3DT-only device whose unit name matches an AX vehicle | 8, plus 7 AX partner serials and 3 no-serial AX lines |
| Serial with only ΜΗ_ΧΡΕΩΣΗ lines | 3 |

`expected_counts.json` holds the same counts as section 4, computed on the fixtures. Use it as the expected values for fixture-level tests.

What was replaced, consistently across the three files:

- IMEI / SERIAL / Identifier: one fake per real ID everywhere, same length, digits stay digits, first two characters kept (IMEI type prefix). An IMEI written inside a unit name or the listing `Information` field gets the same fake.
- SIMs (AX `SIM`, listing `Unit SIM`, `Sim Code`): `+` and the first 4 digits kept, the rest replaced, same fake for the same number.
- Names, plates, unit names, `Έργο Όνομα`, `Job Number`, `Διευθυντής`, `Unit Group`, `Tags`, `Notes`, `Information`, `Color`, model columns: letter runs and digit runs are replaced separately and consistently. Greek stays Greek, Latin stays Latin, and Greek letters that look Latin are replaced by letters that also have a look-alike. So `ΙΚΑ-1234` in AX and `IKA 1234 (x)` in 3DT still produce the same vehicle key.
- Company and customer names: replaced the same way, except G4S, G4S DEMO COMPANY and any name that matches a rule (kept as-is so the rules still fire).
- `Κωδ.Πελ.` and `Κωδ.Πελ.Τιμ.` (one shared mapping), `Συμφωνία`, `Κωδ Σύμβασης`, `Έργο Κωδικός`, `Κωδ.Τελ.Τιμ.`, `VIN`: digits after the first `-` or `_` replaced per value. Prefixes such as `009-` and `00ΤΥΔ_` stay.
- Blanked: invoice `Service Cost`, `Address`, `Cost`, `Active Service Cost`, `Active Address Cost`, `Total Cost`; AX `Τιμή`, `Έκπτωση Fix`, `Σύνολο`, `Υπόλοιπο Πελάτη`, `email`, `email2`, `Διαχειριστής`, `Υπεύθυνος`, `Εργαζόμενος`.
- Kept: dates, statuses, service names and codes, product, project group, billing frequency, network, make, unit model, tracker type, hours.

Checks run on the generated files, all passed:

- Sheet names and header rows are identical to the real files. Unit listing rows 1 to 3 have the same text in every merged cell. The one difference: row 3 cells are empty instead of holding `''`, and both read as blank.
- Rows per device and per AX sheet match the real files.
- Every real ID maps to exactly one fake in all three files.
- No real device ID, e-mail address, or real non-rule company, customer, unit name or plate is left in any cell. The only real words left are vehicle makes in the `Make` column (VOLVO, AUSA).
- Relationships are preserved, comparing real rows of the chosen devices with the fixture: invoice ∩ AX 111, invoice ∩ listing 164, AX ∩ listing 113, devices on both sheets 34, 3DT-only devices with a vehicle match 7 (8 including AX lines without a serial), plate-pattern probable swaps 7, and the same company↔customer pair sizes and devices-per-customer distribution.

The fakes come from a random secret that isn't stored, so they can't be reversed. `make_fixtures.py --seed N` gives repeatable output if you need it. Re-running without a seed produces different fake values and a different random sample, so commit the generated files rather than regenerating them in CI.

## 4. Counts from the real files

Method: `tools/real_counts.py` with pandas, every cell read as text. Normalised ID = trim, upper-case, remove all whitespace (Excel: `=UPPER(SUBSTITUTE(TRIM(A2)," ",""))`, though `SUBSTITUTE` only removes spaces, and pandas also strips tabs and line breaks). Blank = empty after trimming. AX is counted before any de-duplication. The Excel column shows how to reproduce each number by hand.

### 3DT invoice, sheet `November 2026`

| Count | Value | Excel equivalent |
|---|---|---|
| Data rows | 30,792 | `COUNTA` of column A minus header |
| Rows with a blank IMEI | 10 | `COUNTIFS` on the normalised IMEI = "" |
| Unique normalised IMEIs | 17,776 | Remove Duplicates on normalised IMEI, minus the blank |
| Rows per Service Name | Google 12,822 · Ultimate 11,853 · SVR 2,782 · Advanced 1,884 · Base 1,277 · Media Enabled 174 | pivot, rows = Service Name, count |
| Distinct Company | 3,980 (same after trim + upper-case) | Remove Duplicates on Company |
| Invoice numbers | 27032 on all 30,792 rows | pivot on Invoice |

### AX, per sheet

| Count | Sheet `41` | Sheet `49` | Excel equivalent |
|---|---|---|---|
| Data rows | 17,207 | 13,769 | `COUNTA` minus header |
| ΧΡΕΩΣΗ rows | 17,027 | 13,466 | `COUNTIFS(S:S,"ΧΡΕΩΣΗ")` |
| ΜΗ_ΧΡΕΩΣΗ rows | 180 | 303 | `COUNTIFS(S:S,"ΜΗ_ΧΡΕΩΣΗ")` |
| Other values in `Ιδιότητα Γρ.` | 0 | 0 | |
| Unique normalised SERIALs | 9,757 | 12,485 | Remove Duplicates on normalised SERIAL, minus blank |
| Rows with a blank SERIAL | 1,186 | 753 | `COUNTIFS` normalised SERIAL = "" |

### AX, both sheets together (30,976 rows)

| Count | Value | Excel equivalent |
|---|---|---|
| (Συμφωνία, Αρ.Γρ.) pairs appearing more than once | 0 pairs, 0 rows | helper column `=H2&"|"&I2`, `COUNTIF` > 1 |
| Unique SERIALs found on both sheets | 4,218 | unique list per sheet, `COUNTIF` of one in the other |
| Unique SERIALs on any line | 18,024 | |
| Charged serials (at least one ΧΡΕΩΣΗ line) | 17,909 | filter ΧΡΕΩΣΗ, Remove Duplicates on normalised SERIAL |
| Serials with only ΜΗ_ΧΡΕΩΣΗ lines | 115 | |
| ΧΡΕΩΣΗ lines with `Λήξη Υπηρεσίας` before 1/11/2026 (1900-01-01 left out) | 881 | `COUNTIFS(S:S,"ΧΡΕΩΣΗ",AD:AD,">"&DATE(1900,1,1),AD:AD,"<"&DATE(2026,11,1))` |
| ΧΡΕΩΣΗ lines with `Λήξη Υπηρεσίας` before 1/12/2026 | 888 | same with `DATE(2026,12,1)` |
| All lines (any `Ιδιότητα Γρ.`) ending before 1/12/2026 | 1,103 | same without the ΧΡΕΩΣΗ condition |
| ΧΡΕΩΣΗ lines with `Λήξη Υπηρεσίας` = 1900-01-01 | 29,543 | |
| SERIALs charged to more than one `Κωδ.Πελ.Τιμ.` | 10 | pivot SERIAL × distinct count of Κωδ.Πελ.Τιμ. on ΧΡΕΩΣΗ lines |

The plan's 1,103 counted **all** lines ending before 1/12/2026. Restricted to ΧΡΕΩΣΗ it's 888, and 881 of them had already ended before November started. Only 7 charge lines ended during November itself.

### Unit listing

| Count | Value | Excel equivalent |
|---|---|---|
| Data rows (below the header on row 4) | 24,700 | `COUNTA` of column A from row 5 |
| Rows with a blank Identifier | 55 | |
| Unique normalised Identifiers | 24,595 | Remove Duplicates, minus blank |
| Identifiers appearing more than once | 47 (in 97 rows) | `COUNTIF` > 1 on normalised Identifier |
| Active rows / Inactive rows | 16,859 / 7,841 | `COUNTIFS` on Status |

The plan said 24,596 unique and 104 duplicates. That counted the 55 blank rows as one Identifier and the extra rows as duplicates. The correct figures are the ones above.

### Overlaps (unique normalised IDs)

| Count | Value |
|---|---|
| Invoice IMEIs ∩ AX charged serials | 15,782 |
| Invoice IMEIs ∩ listing Identifiers | 17,738 |
| AX charged serials ∩ listing Identifiers | 16,089 |
| In all three | 15,782 |
| Invoice IMEIs not in the listing | 38 |
| Active listing units neither invoiced nor charged | 100 |

Every device that is both invoiced and charged is also in the listing.

## 5. Phase 2: reconciliation totals (`real_recon_2026-11.json`)

`test_real_recon.py` compares the engine with totals the owner works out with their own script
(not the engine, not `monthly_recon.py`), using the definitions in `docs/specs/phase-2.json` and
the method in `../fixtures/EXPECTED.md`, section "Phase 2". Each section is skipped until it is in
the file. Counts are aggregates only: no device keys, plates or names.

```json
{
  "td_outcomes": {"matched_id": 0, "ended_line_still_invoiced": 0, "routes": 0, "template": 0,
                  "standby": 0, "once": 0, "matched_vehicle": 0, "unexplained": 0},
  "ax_outcomes": {"matched_id": 0, "matched_vehicle": 0, "ax_only": 0},
  "unexplained_split": {"company_in_ax|Active": 0, "company_in_ax|Inactive": 0,
                        "company_in_ax|not_in_listing": 0, "company_not_in_ax|Active": 0,
                        "company_not_in_ax|Inactive": 0, "company_not_in_ax|not_in_listing": 0},
  "active_units": {"g4s_internal": 0, "routes": 0, "template": 0, "standby": 0, "once": 0,
                   "vehicle_billed_other_serial": 0, "vehicle_billed_no_serial": 0,
                   "ax_line_not_charged": 0, "not_invoiced_anywhere": 0},
  "billing_flags": {"overdue": 0, "no_last_invoice_date": 0, "unknown_frequency": 0}
}
```

Leave out any key whose count is 0. Run: `uv run pytest -m real_data tests/real_data/test_real_recon.py -s`.
