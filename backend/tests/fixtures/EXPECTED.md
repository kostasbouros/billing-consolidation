# Expected values for the fixtures

The fixture tests (`tests/unit/imports/test_fixtures.py`) and the real-file tests
(`tests/real_data/test_real_files.py`) use the numbers below, typed into the tests by hand.

## Where they come from

- **Real files:** the owner's counts of 20 December 2026, made with `tools/real_counts.py`
  (pandas, every cell read as text). The method for each number, with its Excel equivalent, is
  in `tests/real_data/README.md`, section 4. Raw values: `tests/real_data/real_counts_2026-11.json`.
- **Fixtures:** the same script run on the three fixture files (`expected_counts.json`).
  Claude counted them again from the raw cells with openpyxl, without the parsers, and every
  number agreed.

None of them comes from the parsers under test or from `monthly_recon.py`. A changed value
needs the owner's approval, in the same commit, with the reason.

## Definitions

- Normalised ID: trim, upper-case, remove all whitespace. Blank: empty after trimming.
- Charged: `Ιδιότητα Γρ.` (AX column S) = `ΧΡΕΩΣΗ`. Not charged: `ΜΗ_ΧΡΕΩΣΗ`.
- Ended: `Λήξη Υπηρεσίας` before the date given; `1900-01-01` means no end and is left out.
- AX counts are before de-duplication (there are no duplicate `(Συμφωνία, Αρ.Γρ.)` pairs).

## Values

| Count | Fixtures | Real files |
|---|---:|---:|
| **3DT invoice** (sheet `November 2026`, invoice 27032) | | |
| Data rows | 311 | 30,792 |
| Rows with a blank IMEI | 10 | 10 |
| Unique IMEIs | 169 | 17,776 |
| Google / Ultimate / SVR / Advanced / Base / Media Enabled rows | 132 / 129 / 24 / 12 / 11 / 3 | 12,822 / 11,853 / 2,782 / 1,884 / 1,277 / 174 |
| Distinct companies | 107 | 3,980 |
| **AX sheet 41** | | |
| Data rows | 130 | 17,207 |
| ΧΡΕΩΣΗ / ΜΗ_ΧΡΕΩΣΗ rows | 129 / 1 | 17,027 / 180 |
| Unique SERIALs | 74 | 9,757 |
| Rows with a blank SERIAL | 6 | 1,186 |
| **AX sheet 49** | | |
| Data rows | 103 | 13,769 |
| ΧΡΕΩΣΗ / ΜΗ_ΧΡΕΩΣΗ rows | 100 / 3 | 13,466 / 303 |
| Unique SERIALs | 96 | 12,485 |
| Rows with a blank SERIAL | 2 | 753 |
| **AX, both sheets** | | |
| Data rows | 233 | 30,976 |
| Duplicate (Συμφωνία, Αρ.Γρ.) pairs | 0 | 0 |
| SERIALs on both sheets | 34 | 4,218 |
| SERIALs on any line | 136 | 18,024 |
| Charged SERIALs | 132 | 17,909 |
| SERIALs with only ΜΗ_ΧΡΕΩΣΗ lines | 4 | 115 |
| ΧΡΕΩΣΗ lines ended before 1/11/2026 | 15 | 881 |
| ΧΡΕΩΣΗ lines ended before 1/12/2026 | 18 | 888 |
| All lines ended before 1/12/2026 | 18 | 1,103 |
| ΧΡΕΩΣΗ lines with end 1900-01-01 | 211 | 29,543 |
| SERIALs charged to more than one `Κωδ.Πελ.Τιμ.` | 4 | 10 |
| **Unit listing** (snapshot 26/11/2026 11:02, GMT+02:00) | | |
| Data rows | 187 | 24,700 |
| Rows with a blank Identifier | 2 | 55 |
| Unique Identifiers | 177 | 24,595 |
| Identifiers on more than one row / rows they cover | 8 / 16 | 47 / 97 |
| Active / Inactive rows | 149 / 38 | 16,859 / 7,841 |
| **Overlaps** (unique normalised IDs) | | |
| Invoice ∩ AX charged | 111 | 15,782 |
| Invoice ∩ listing | 164 | 17,738 |
| AX charged ∩ listing | 113 | 16,089 |
| All three | 111 | 15,782 |
| Invoiced, not in the listing | 5 | 38 |
| Active in the listing, neither invoiced nor charged | 9 | 100 |

## How the fixtures were made

201 devices picked by case, plus rows with no device ID (see `manifest.csv` and
`tests/real_data/README.md`, section 3). The fakes come from a random secret that was not kept,
so regenerating gives different files: commit these, don't regenerate them in CI.

## Phase 2: reconciliation golden values (period 2026-11)

Definitions: `docs/specs/phase-2.json`. Counted on 20 December 2026 by Claude with a one-off script
that reads the raw fixture cells with openpyxl and imports nothing from `app/`. Every 3DT and AX
device was then checked one by one against its `manifest.csv` label (the owner's anonymiser), and
each disagreement was traced to a cell value (below). Not from the engine, not from `monthly_recon.py`.

Method in short: 3DT side = unique device keys over invoice lines, after dropping each *line* whose
company is on the disregard list (a device with lines under another company stays). AX side = unique
SERIAL keys with a ΧΡΕΩΣΗ line active in November (start blank or ≤ 30/11, end 1900-01-01, blank or
≥ 1/11). Vehicle key: upper-case, accents removed, every Greek letter written as a Latin one
(look-alikes as before; Γ→G Δ→D Θ→Q Λ→L Ξ→J Π→P Σ→S Φ→F Ψ→Y Ω→W), then only A-Z and 0-9, at least
5 characters. Recounted with this rule on 20 Dec 2026: every value below is unchanged from the
first count, which used `monthly_recon.py` `nm()`. Unit status from the first listing row per
Identifier.

| Count | Fixtures |
|---|---:|
| 3DT devices (after disregard) | 169 |
| Devices dropped by the disregard rule | 0 |
| AX side: serials with a ΧΡΕΩΣΗ line active in the period | 116 |
| Serials whose ΧΡΕΩΣΗ lines all ended before 1/11/2026 | 15 |
| Serials whose ΧΡΕΩΣΗ lines have not started by 30/11/2026 | 1 |
| **3DT devices by outcome** | |
| matched_id | 97 |
| ended_line_still_invoiced | 13 |
| routes / template / standby / once | 6 / 3 / 6 / 2 |
| matched_vehicle (swap / other serial / no serial) | 8 (7 / 0 / 1) |
| unexplained | 34 |
| Sum (= 3DT devices) | 169 |
| **AX-side devices by outcome** | |
| matched_id / matched_vehicle / ax_only | 97 / 7 / 12 |
| **Unexplained split** (company in AX = has a matched_id or matched_vehicle device) | |
| Company in AX: Active / Inactive / not in listing | 10 / 4 / 0 |
| Company not in AX: Active / Inactive / not in listing | 9 / 8 / 3 |
| Unexplained with review reason ax_line_not_started | 1 |
| probable_swap devices | 14 |
| AX-side serials with active ΧΡΕΩΣΗ lines for more than one Κωδ.Πελ.Τιμ. | 4 |
| **Active-units check** | |
| Active units (first row per Identifier) | 145 |
| Active, on no invoice line and not on the AX side | 9 |
| of which g4s_internal / any other category | 9 / 0 |
| **Billing currency** (Μηνιαίο 1, Τρίμηνη 3, Εξαμηνιαία 6, Ετήσια 12, Διετία 24 months) | |
| Active ΧΡΕΩΣΗ lines | 213 |
| Overdue (last invoice date + frequency < 30/11/2026) / no last invoice date / unknown frequency | 0 / 0 / 0 |

Where the result differs from a manifest label, and why:

- 4 `invoice_and_ax` and 3 `inactive_unit_on_invoice` devices are ended_line_still_invoiced: their
  only ΧΡΕΩΣΗ lines end on 30/09 or 31/10/2026.
- `868047036382312` (`invoice_and_ax`) is unexplained: its only line starts on 1/12/2026.
- `351249503264465` and `868858802622764` (`company_G4S_DEMO`) are matched_id: they also have
  invoice lines under another company, and only the G4S DEMO COMPANY lines are dropped.
- `355918690532256` and `358146939884595` (`ax_only`) are not on the AX side: their lines end on 30/09/2026.
- All 9 active-unit candidates belong to the company `G4S` in the listing, so all are
  g4s_internal; the manifest labels 8 of them `active_unit_billed_nowhere` (made before change 3).
  The Phase 1 count of 9 used any ΧΡΕΩΣΗ line; with the active-in-period rule it is still 9.

The fixtures have no device for: matched_vehicle "other serial", the active-units categories other
than g4s_internal, and an overdue line. Those are covered by unit tests with hand-built rows.
