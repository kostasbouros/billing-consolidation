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
