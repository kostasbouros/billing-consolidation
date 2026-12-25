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
| 3DT devices (after disregard), on the invoice | 169 |
| of which counted in the figures (169 − 12 inactive_not_billed) | 157 |
| Devices dropped by the disregard rule | 0 |
| AX side: serials with a ΧΡΕΩΣΗ line active in the period | 116 |
| Serials whose ΧΡΕΩΣΗ lines all ended before 1/11/2026 | 15 |
| Serials whose ΧΡΕΩΣΗ lines have not started by 30/11/2026 | 1 |
| **3DT devices by outcome** | |
| matched_id | 97 |
| ended_line_still_invoiced | 13 |
| routes / template / standby / once | 6 / 3 / 6 / 2 |
| matched_vehicle (swap / other serial / no serial) | 8 (7 / 0 / 1) |
| unexplained | 22 |
| inactive_not_billed (in no figure; see "Inactive, not billed") | 12 |
| Sum (= 3DT devices) | 169 |
| **AX-side devices by outcome** | |
| matched_id / matched_vehicle / ax_only | 97 / 7 / 12 |
| **Unexplained split** (company in AX = has a matched_id or matched_vehicle device) | |
| Company in AX: Active / Inactive / not in listing | 10 / 0 / 0 |
| Company not in AX: Active / Inactive / not in listing | 9 / 0 / 3 |
| Unexplained with review reason ax_line_not_started | 1 |
| Unexplained with review reason ax_line_not_charged (serial only on ΜΗ_ΧΡΕΩΣΗ lines; all Active) | 4 |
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

## Phase 4: period_kpi golden values (period 2026-11)

Definitions: `docs/specs/phase-4.json` (open risks) and the owner's choice of 21 December 2026 for
match %. Counted on 21 December 2026 by Claude with a one-off script that reads the raw fixture
cells with openpyxl and imports nothing from `app/` (it reads only the rule files' text). The
script first reproduced every Phase 2 outcome total above (169 on the 3DT side, 116 on the AX side);
only then were its new counts taken. Not from the engine, not from `monthly_recon.py`.

Old `dash_history.csv` names map onto the engine's outcomes: matched = matched_id, td_only =
unexplained, templates = template, name_matched = matched_vehicle on the 3DT side. "3DT side"
counts are over devices on the invoice, without the 12 inactive_not_billed.

| period_kpi column | Definition | Fixtures |
|---|---|---:|
| td_units / ax_units | counted 3DT devices / AX-side serials | 157 / 116 |
| matched / td_only / ax_only | 3DT matched_id / 3DT unexplained / ax_only | 97 / 22 / 12 |
| routes / templates / standby / once | 3DT devices with that outcome | 6 / 3 / 6 / 2 |
| name_matched | 3DT matched_vehicle | 8 |
| ended_line_still_invoiced | 3DT devices | 13 |
| probable_swaps | devices flagged, both sides | 14 |
| td_only_name_match | unexplained devices whose unit name matches an AX vehicle (always 0: those become matched_vehicle) | 0 |
| ax_only_name_match | ax_only devices whose AX vehicle matches any 3DT unit name | 0 |
| td_only_silent_90d | unexplained devices whose first listing row says more than `silent_unit_days` (90) days ago; minutes or hours ago count as 0 | 2 |
| ax_vehicles_without_serial | ΧΡΕΩΣΗ lines active in the period with a blank SERIAL (lines, not vehicles) | 8 |
| customers_ok / customers_routes | customer rows flagged ok / routes | 64 / 2 |
| customers_gap | customer rows flagged 3dt_bills_more, ax_bills_more or same_count_different_units (15 + 4 + 0) | 19 |
| match_pct | (3DT matched_id + matched_vehicle) ÷ 3DT devices × 100, two decimals: 105 ÷ 157 | 66.88 |

Customer rows (step 8): 100 in all; flags ok 64, 3dt_bills_more 15, matched_vehicle 5, standby 6,
ax_bills_more 4, template 3, routes 2, once 1.

### Result endpoint counts (same script and date)

All 188 devices of the run (169 on the 3DT side plus 19 AX-side serials not invoiced). Unit fields
come from the first listing row per Identifier; Product Info as written.

| Filter or breakdown | Fixtures |
|---|---:|
| Unit status Active / Inactive / not in the listing | 136 / 28 / 24 |
| Product Info `SFM`, in the device grid / in the product breakdown | 90 / 86 |
| 3DT company `PKEA_BBP` (the company of each device's last line), in the grid / counted | 24 / 23 |
| Customer `542655552`, in the grid / counted | 44 / 42 |
| Region greece / international (164 of 169 invoice IMEIs are in the listing, so the invoice is Greek) | 169 / 0 |
| Counted 3DT devices per service: Google / Ultimate / SVR / Advanced / Base / Media Enabled | 116 / 113 / 23 / 11 / 10 / 2 |
| Google devices that are matched_id | 70 |

## Team KPIs (23 December 2026)

Definitions: ADR 0006, addendum of 23 December 2026. The November values are the hand counts above,
combined by hand; none comes from the code under test.

| KPI | From | Fixtures |
|---|---|---:|
| Match % / devices not matched | 105 ÷ 157; 157 − 105 | 66.88 / 52 |
| Unexplained and silent | td_only_silent_90d | 2 |
| Probable swaps | probable_swap devices, both sides | 14 |
| Customers with a gap / customer rows | customers_gap / customer rows | 19 / 100 |
| Overdue AX lines | Overdue | 0 |
| Active, not billed | active units in any category but g4s_internal | 0 |

The fixtures hold one month, so `tests/api/test_team_kpis_api.py` builds September from November by
hand: leave out the 19 Active unexplained devices, make the 6 `routes` devices unexplained, and add one
unexplained device that is not in November at all. September then has 22 − 19 + 6 + 1 = 10 unexplained:

| From September to November | Working | Count |
|---|---|---:|
| New unexplained | the 19 left out | 19 |
| Unexplained in both months | 22 − 19 | 3 |
| Resolved | 6 routes + 1 that left the invoice | 7 |
| Check | 10 − 7 + 19 = 22; 3 + 19 = 22 | |

### Widgets by month (24 December 2026)

The same September and November; October has no run. From the tables above, by hand: the device added to
September is on the AX side, so it is not on the invoice.

| Count | Working for September | September | October | November |
|---|---|---:|---:|---:|
| Unexplained | 22 − 19 + 6 + 1 | 10 | none | 22 |
| 3DT invoiced devices | 157 − 19 | 138 | none | 157 |
| of which matched_id / matched_vehicle | unchanged | 97 / 8 | none | 97 / 8 |
| of which unexplained | 22 − 19 + 6 | 9 | none | 22 |
| of which ended_line_still_invoiced | unchanged | 13 | none | 13 |
| of which routes | all 6 became unexplained | 0 | none | 6 |
| of which template / standby / once | unchanged | 3 / 6 / 2 | none | 3 / 6 / 2 |
| Match % | 105 ÷ 138; 105 ÷ 157 | 76.09 | none | 66.88 |
| not matched | 138 − 105; 157 − 105 | 33 | none | 52 |
| New unexplained | September has no earlier month | none | none | 19 |

## Connections (24 December 2026)

Definitions: `docs/superpowers/specs/2026-12-24-connections-dashboard-design.md`. Counted straight from
the three workbooks with openpyxl, using no portal code: AX lines on both sheets, unique (Συμφωνία,
Αρ.Γρ.); connections are unique Job Numbers; 3DT is unique IMEIs on the invoice by the Product Info of
their first listing row. "No product" is 3 with a blank Product Info and 5 not in the listing. The 12 inactive_not_billed
devices are left out of the 3DT column.

| Product | 3DT | Connections | Subscriptions | Sheet 49 | Sheet 41 |
|---|---:|---:|---:|---:|---:|
| CIT | 8 | 12 | 18 | 13 | 5 |
| International Markets | 0 | 1 | 1 | 1 | 0 |
| PEOPLE | 2 | 0 | 0 | 0 | 0 |
| SAM | 12 | 9 | 14 | 4 | 10 |
| SFM | 86 | 90 | 103 | 55 | 48 |
| SSC | 7 | 1 | 1 | 1 | 0 |
| SVT | 0 | 2 | 2 | 0 | 2 |
| WITH U CAR | 9 | 9 | 23 | 7 | 16 |
| WITH U MOTO | 25 | 22 | 71 | 22 | 49 |
| No product | 8 | 0 | 0 | 0 | 0 |
| Total | 157 | 146 | 233 | 103 | 130 |

B2C (WITH U CAR + WITH U MOTO) is 9 + 22 = 31 connections; B2B is 146 - 31 = 115.

### Growth (25 December 2026)

Worked by hand from the Connections table above; no portal code. Two earlier months are made in the test
from November's agreements lines, and have no run:

- **October 2026**: without the 23 WITH U CAR lines, and with the 18 CIT lines renamed to OLD PRODUCT.
- **December 2025**: without the 2 SVT lines.

No connection of the fixture is in two products (the products add up to 146), so taking a product away
takes its connections away.

| Connections | Dec 2025 | Oct 2026 | Nov 2026 | Nov against Oct | 2026 against 2025 |
|---|---:|---:|---:|---|---|
| All | 146 − 2 = 144 | 146 − 9 = 137 | 146 | +9, 9 ÷ 137 = 6.6% | +2, 2 ÷ 144 = 1.4% |
| WITH U CAR | 9 | 0 | 9 | +9, no % (from 0) | 0, 0.0% |
| OLD PRODUCT | 0 | 12 | 0 | −12, −100.0% | 0, no % (from 0) |
| CIT | 12 | 0 | 12 | +12, no % | 0, 0.0% |
| SVT | 0 | 2 | 2 | 0, 0.0% | +2, no % |

Subscriptions: 233 − 2 = 231, 233 − 23 = 210, 233. November against October +23, 23 ÷ 210 = 11.0%; 2026
against 2025 +2, 2 ÷ 231 = 0.9%.

Devices, from "Widgets by month": Unexplained 10 in September and 22 in November is +12, 12 ÷ 10 = 120.0%,
but the two are not neighbours, so by month nothing is compared. With September's run moved to November
2025, "the same month a year before" gives exactly that. Match % goes from 76.09 to 66.88: −9.21 points,
and no %.

### Splits by a column of the files (25 December 2026)

Counted from the three raw workbooks with a script that uses no portal code (openpyxl only). It first gave
the known totals: 233 agreement lines, 146 connections and 169 invoiced devices. Counted again without the 12
inactive_not_billed devices on 25 December 2026, after the script had given every earlier figure. "None" is an empty cell, or
the date 1900-01-01, which AX writes for "no end".

Connections (unique job numbers) and subscriptions (lines), from the agreements file:

| Column | Subscriptions | Connections |
|---|---|---|
| Πάροχος Δικτύου | VODAFONE G 110, none 89, VODAFONE 17, COSMOTE 14, NO SIM 3 | 73, 52, 11, 7, 3 |
| Περ.Τιμ/σης | Τρίμηνη 106, Ετήσια 101, Μηνιαίο 24, Διετία 1, Εξαμηνιαία 1 | 83, 37, 24, 1, 1 |
| Έναρξη Υπηρεσίας, year | 2024 67, 2026 63, 2025 45, 2023 27, 2022 18, 2021 5, 2020 4, 2019 3, 2017 1 | 37, 37, 27, 27, 11, 5, 2, 1, 1 |
| Λήξη Υπηρεσίας, month | none 215, 2026-10 11, 2026-09 4, 2026-11 3 | 128, 11, 4, 3 |
| Ημ.Τελ.Τιμ., quarter | 2026-Q4 132, 2026-Q1 68, 2026-Q3 18, 2026-Q2 11, none 4 | 107, 24, 8, 3, 4 |
| Κωδ.Πελ.Τιμ., the three largest | 542655552 34, 797858490 10, 317052623 9 | 542655552 34, 523498197 6, 797858490 5 |

Connections of SFM alone (90) by Πάροχος Δικτύου: VODAFONE G 47, none 28, VODAFONE 9, COSMOTE 3, NO SIM 3.

The 157 counted devices of the invoice, by a column of the unit listing (the row with the device's Identifier) or of the AX
lines with its SERIAL, whether charged or ended:

| Column | Devices |
|---|---|
| Unit Model, the four largest | FMC920 17, FMB120 14, FMC130 13, GL500/GL505 12 (then FMB920 11); none 44 |
| Product Type | SFM 88, WITH U MOTO 26, SAM 11, WITH U CAR 9, CIT 8, SSC 7, People 2; none 6 |
| Created Date, year | 2023 35, 2024 35, 2025 31, 2026 26, 2020 11, 2022 10, 2021 4; none 5 |
| Πάροχος Δικτύου | VODAFONE G 64, VODAFONE 10, COSMOTE 7; none 76 |
| Περ.Τιμ/σης | Τρίμηνη 69, Ετήσια 32, Μηνιαίο 14, Εξαμηνιαία 1; none 42 (one device is in two) |
| Start Utc, year | 2026 91, 2025 23, 2023 16, 2024 16, 2022 12; none 0 (one device is in two) |

## Inactive, not billed (25 December 2026)

Reason: the owner decided that a device which AX does not bill and which is Inactive in the unit listing is
not Unexplained, needs no follow-up and is left out of the month's figures (ADR 0015). The owner approved the
change of golden values with the plan; the tables above already hold the new ones.

Counted by Claude from the raw fixture cells with openpyxl, importing nothing from `app/`. The script first
gave every old value below, then the new ones. The 12 devices are the Inactive ones of the old unexplained split
(4 with their company in AX, 8 without). The one not-started device is Active, so it stays unexplained.

| Value | Before | Now |
|---|---:|---:|
| Unexplained / inactive_not_billed | 34 / none | 22 / 12 |
| 3DT devices counted | 169 | 157 |
| Match % / not matched | 62.13 / 64 | 66.88 / 52 |
| Unexplained and silent | 7 | 2 |
| Customer rows / ok / 3dt_bills_more / with a gap | 108 / 63 / 24 / 28 | 100 / 64 / 15 / 19 |
| Google / Ultimate / SVR / Advanced / Base / Media Enabled | 124 / 121 / 24 / 12 / 11 / 3 | 116 / 113 / 23 / 11 / 10 / 2 |
| 3DT by product: SFM / SAM / CAR / MOTO / none | 90 / 13 / 10 / 29 / 10 | 86 / 12 / 9 / 25 / 8 |

Unchanged: matched_id 97, matched_vehicle 8 / 7, ended 13, routes / template / standby / once 6 / 3 / 6 / 2,
ax_only 12, probable swaps 14, 188 devices in the run and in the unfiltered device grid.

The dashboards' "All devices" figure is 188 − 12 = 176 (owner, 25 December 2026: these devices are left out of it
too). By hand, less the inactive ones: customer 542655552 has 44 − 2 = 42, Greece 169 − 12 = 157.

## Own categories (25 December 2026)

What a category made by users does to the fixtures (ADR 0016). No value above changes, because no category exists
until someone makes one.

Counted by Claude from the raw fixture cells with openpyxl, importing nothing from `app/`. The script first gave the
values above, then listed each device under its customer: the code (`Κωδ.Πελ.Τιμ.`) of its active charged AX line, or
else the code its 3DT company is most often matched to by ID, or else the 3DT company.

The category has one rule: customer is the AX name of 542655552. That customer has 44 devices:

| matched_id | matched_vehicle | unexplained | inactive_not_billed | ax_only | All |
|---:|---:|---:|---:|---:|---:|
| 22 | 10 | 6 | 2 | 4 | 44 |

| Value | No category | All devices | Only without a match |
|---|---:|---:|---:|
| Devices in the category | 0 | 44 | 10 (6 + 4) |
| Outcome own_category | 0 | 10 | 10 |
| Unexplained | 22 | 16 | 16 |
| ax_only | 12 | 8 | 8 |
| 3DT devices / match % | 157 / 66.88 | 157 / 66.88 | 157 / 66.88 |

The workbook's By category sheet leaves the 2 inactive ones out (owner, 25 December 2026): its Total is
22 + 10 + 10 = 42. The "All devices" figure split by category gives the same 42, and 176 − 42 = 134 with no category.

With a second condition, product is SFM, it has 35 devices: matched_id 22, matched_vehicle 5, unexplained 6,
inactive_not_billed 2.
