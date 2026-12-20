"""Aggregate counts from the real source files (no personal data in the output).
Usage: python -I real_counts.py <invoice.xlsx> <ax.xlsx> <unit_listing.xlsx> <out.json>
Normalised ID = trim, upper-case, remove all whitespace. Blank = empty after trimming."""
import sys, json, pandas as pd
inv_f, ax_f, us_f, out = sys.argv[1:5]
N = lambda s: s.fillna('').astype(str).str.strip().str.upper().str.replace(r'\s+', '', regex=True)
R = {}
inv = pd.read_excel(inv_f, sheet_name=None, dtype=str)
assert len(inv) == 1
(inv_sheet, i), = inv.items()
i['k'] = N(i['IMEI'])
R['invoice'] = {
    'sheet': inv_sheet,
    'data_rows': len(i),
    'blank_imei_rows': int((i.k == '').sum()),
    'unique_normalised_imeis': int(i.k[i.k != ''].nunique()),
    'rows_per_service_name': {k: int(v) for k, v in i['Service Name'].value_counts().items()},
    'distinct_company_raw': int(i['Company'].nunique()),
    'distinct_company_trimmed_upper': int(i['Company'].fillna('').str.strip().str.upper().nunique()),
    'invoice_numbers': {k: int(v) for k, v in i['Invoice'].value_counts().items()},
}
x = pd.read_excel(ax_f, sheet_name=None, dtype=str)
R['ax'] = {'sheets_in_order': list(x.keys()), 'per_sheet': {}}
frames = []
for name, df in x.items():
    df = df.copy(); df['sheet'] = name; df['k'] = N(df['SERIAL'])
    frames.append(df)
    R['ax']['per_sheet'][name] = {
        'data_rows': len(df),
        'charge_rows_ΧΡΕΩΣΗ': int((df['Ιδιότητα Γρ.'] == 'ΧΡΕΩΣΗ').sum()),
        'no_charge_rows_ΜΗ_ΧΡΕΩΣΗ': int((df['Ιδιότητα Γρ.'] == 'ΜΗ_ΧΡΕΩΣΗ').sum()),
        'other_charge_type_rows': int((~df['Ιδιότητα Γρ.'].isin(['ΧΡΕΩΣΗ', 'ΜΗ_ΧΡΕΩΣΗ'])).sum()),
        'unique_normalised_serials': int(df.k[df.k != ''].nunique()),
        'blank_serial_rows': int((df.k == '').sum()),
    }
a = pd.concat(frames, ignore_index=True)
dup = a.duplicated(['Συμφωνία', 'Αρ.Γρ.'], keep=False)
per_sheet = a[a.k != ''].groupby('k').sheet.nunique()
ch = a[(a['Ιδιότητα Γρ.'] == 'ΧΡΕΩΣΗ') & (a.k != '')]
end = pd.to_datetime(a['Λήξη Υπηρεσίας'], errors='coerce')
real_end = end.notna() & (end.dt.year > 1900)
is_ch = a['Ιδιότητα Γρ.'] == 'ΧΡΕΩΣΗ'
cust_per_serial = ch.groupby('k')['Κωδ.Πελ.Τιμ.'].nunique()
R['ax']['both_sheets'] = {
    'data_rows': len(a),
    'duplicate_agreement_line_pairs': int(a[dup].drop_duplicates(['Συμφωνία', 'Αρ.Γρ.']).shape[0]),
    'rows_in_duplicate_pairs': int(dup.sum()),
    'unique_serials_on_both_sheets': int((per_sheet > 1).sum()),
    'unique_serials_any_line': int(per_sheet.shape[0]),
    'charged_serials': int(ch.k.nunique()),
    'charge_lines_end_before_2026_11_01': int((is_ch & real_end & (end < '2026-11-01')).sum()),
    'charge_lines_end_before_2026_12_01': int((is_ch & real_end & (end < '2026-12-01')).sum()),
    'all_lines_end_before_2026_12_01': int((real_end & (end < '2026-12-01')).sum()),
    'charge_lines_with_end_1900_01_01': int((is_ch & end.notna() & (end.dt.year == 1900)).sum()),
    'serials_charged_to_more_than_one_billing_customer': int((cust_per_serial > 1).sum()),
    'serials_with_only_no_charge_lines': int(len(set(a.k[a.k != '']) - set(ch.k))),
}
raw = pd.read_excel(us_f, header=None, nrows=3, dtype=str)
us = pd.read_excel(us_f, header=3, dtype=str)
us['k'] = N(us['Identifier'])
vc = us.k[us.k != ''].value_counts()
R['unit_listing'] = {
    'title_row_1': raw.iloc[0, 1], 'row_2': raw.iloc[1, 1],
    'data_rows': len(us),
    'blank_identifier_rows': int((us.k == '').sum()),
    'unique_normalised_identifiers': int(us.k[us.k != ''].nunique()),
    'identifiers_appearing_more_than_once': int((vc > 1).sum()),
    'rows_in_duplicated_identifiers': int(vc[vc > 1].sum()),
    'status_rows': {k: int(v) for k, v in us['Status'].fillna('(blank)').str.strip().value_counts().items()},
}
ik, ak, uk = set(i.k) - {''}, set(ch.k), set(us.k) - {''}
R['overlaps'] = {
    'invoice_imeis_and_ax_charged_serials': len(ik & ak),
    'invoice_imeis_and_listing_identifiers': len(ik & uk),
    'ax_charged_serials_and_listing_identifiers': len(ak & uk),
    'in_all_three': len(ik & ak & uk),
    'invoice_imeis_not_in_listing': len(ik - uk),
    'listing_active_not_invoiced_not_charged': len(set(us.k[(us['Status'].str.strip() == 'Active') & (us.k != '')]) - ik - ak),
}
json.dump(R, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print(json.dumps(R, ensure_ascii=False, indent=2))
