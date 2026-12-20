"""Monthly 3dTracking vs AX connection-count reconciliation.
Usage: python monthly_recon.py "<Billing Dashboard folder>" <output.xlsx> [--all]
Default scope is Greece: the 3dT invoice(s) whose IMEIs appear in the Greek unit status export, plus AX customers
not tied only to international invoices. --all keeps every invoice.
Reads every .xlsx in 'G4S Mobility - 3dTracking Invoices', the newest .xlsx in 'AX Customer Invoicing'
(first sheet only; later sheets are copies) and the newest .xlsx or .csv in 'G4S Mobility Unit Status'.
Pass --status FILE to read the unit status export from another path.
Match key: 3dT IMEI == AX SERIAL (trimmed, upper-case, no spaces). One connection = one unique IMEI/SERIAL.
AX connections = serials with at least one ΧΡΕΩΣΗ line."""
import sys, glob, os, re, pandas as pd
root, out = sys.argv[1], sys.argv[2]
ALL = '--all' in sys.argv
newest = lambda pat: max(glob.glob(pat), key=os.path.getmtime)
n = lambda s: s.fillna('').astype(str).str.strip().str.upper().str.replace(r'\s+', '', regex=True)
inv = pd.concat([pd.read_excel(f, dtype=str).assign(file=os.path.basename(f))
                 for f in sorted(glob.glob(os.path.join(root, 'G4S Mobility - 3dTracking Invoices', '*.xlsx')))])
axf = newest(os.path.join(root, 'AX Customer Invoicing', '*.xlsx'))
a = pd.read_excel(axf, sheet_name=0, dtype=str)
if '--status' in sys.argv:
    usf = sys.argv[sys.argv.index('--status') + 1]
else:
    usf = newest(os.path.join(root, 'G4S Mobility Unit Status', '*.[xc][ls][sv]*'))
us = pd.read_excel(usf, dtype=str) if usf.lower().endswith('.xlsx') else pd.read_csv(usf, dtype=str, skipinitialspace=True)
inv['k'] = n(inv.IMEI); a['k'] = n(a.SERIAL); us['k'] = n(us.Identifier)
inv['ah'] = pd.to_numeric(inv['Active Hours'], errors='coerce')
# Disregard units invoiced under these 3dT companies (exact name, any case).
IGNORE_COS = {'G4S', 'G4S DEMO COMPANY'}
ign = inv.Company.fillna('').str.strip().str.upper().isin(IGNORE_COS)
ignored_units = inv[ign & (inv.k != '')].k.nunique()
inv_all_k = set(inv.k)
inv = inv[~ign]
C = 'Πελάτης Τιμολόγησης'
ch = a[(a['Ιδιότητα Γρ.'] == 'ΧΡΕΩΣΗ') & (a.k != '')]
axu = ch.groupby('k').agg(ax_cust=(C, 'first'), ax_code=('Κωδ.Πελ.Τιμ.', 'first'), product=('PRODUCT', 'first'),
                          grp=('Ομάδα Έργου', 'first'), veh=('Αριθμός οχήματος', 'first'))
iv = inv[inv.k != '']
tdu = iv.groupby('k').agg(td_co=('Company', 'last'), file=('file', 'first'), unit=('Unit Name', 'first'),
                          svc=('Service Name', lambda s: '+'.join(sorted(set(s)))), ah=('ah', 'max'))
d = tdu.join(axu, how='outer')
d['status'] = 'matched'; d.loc[d.ax_cust.isna(), 'status'] = '3dT only'; d.loc[d.td_co.isna(), 'status'] = 'AX only'
# Companies invoiced outside AX serial lines (through routes). One regex per line in invoiced_through_routes.txt
# next to this script, matched case-insensitively against the 3dT company name. Their 3dT-only devices count as invoiced.
ROUTES = '^DTS$|^APM TRANSPORT|ARCESE|^EB ROAD CARGO|^EUROHUB PHARMA|^GEORGI GMBH|^HELLENIC CONTAINER|^MARYMANTES|^TRANSCOM-? ?PHARMA|^XPO'
rf = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'invoiced_through_routes.txt')
if os.path.exists(rf):
    ROUTES = '|'.join(l.strip() for l in open(rf, encoding='utf-8') if l.strip() and not l.startswith('#'))
ROUTE = 'Invoiced through routes'
d.loc[(d.status == '3dT only') & d.td_co.fillna('').str.strip().str.contains(ROUTES, case=False, regex=True), 'status'] = ROUTE
# 3dT companies with "template" in the name are platform templates: no customer invoice needed.
TEMPL = 'No invoice needed (template)'
d.loc[(d.status == '3dT only') & d.td_co.fillna('').str.contains('template', case=False), 'status'] = TEMPL
# 3dT companies named WUC#... / WUM#... are standby devices on the reseller's shelf: we pay 3dT, nothing to invoice.
STBY = 'Standby (reseller stock)'
# Reseller shelf companies: WUC#/WUM# plus the reseller accounts named <name>#<number> (MOTOREX#12moto, petsas#35 ...).
STBY_PAT = r'^((WU[CM]|MOTOREX|MOTOVINIOS|NIKOLAKOPOULOI|PADDOCK|PETSAS|MOTOBOX)#|MOTOBOX MOTO|MOTODIRECT|MOTODROMOS|MOTOHALL|MOTOTREND)'
d.loc[(d.status == '3dT only') & d.td_co.fillna('').str.strip().str.upper().str.match(STBY_PAT), 'status'] = STBY
# Companies already invoiced once in AX (one-off, so no recurring serial lines). One regex per line in invoiced_once.txt.
ONCE = 'Invoiced once (not recurring)'
ONCE_PAT = 'ΔΕΔΔΗΕ ΓΕΝΝΗΤΡΙΕΣ|DEDDIE'
of = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'invoiced_once.txt')
if os.path.exists(of):
    ONCE_PAT = '|'.join(l.strip() for l in open(of, encoding='utf-8') if l.strip() and not l.startswith('#'))
d.loc[(d.status == '3dT only') & d.td_co.fillna('').str.strip().str.contains(ONCE_PAT, case=False, regex=True), 'status'] = ONCE
d = d.join(us.drop_duplicates('k').set_index('k')[['Status', 'Last Data Elapsed', 'Company']].add_prefix('us_'))
d['days_silent'] = d['us_Last Data Elapsed'].str.extract(r'(\d+) days')[0].astype(float)
m = d[d.status == 'matched']
cw = m.groupby(['td_co', 'ax_cust']).size().reset_index(name='n').sort_values('n', ascending=False)
top = cw.drop_duplicates('td_co').set_index('td_co').ax_cust
d['customer'] = d.ax_cust.fillna(d.td_co.map(top))
x = d.customer.isna(); d.loc[x, 'customer'] = d.loc[x, 'td_co'] + d.loc[x, 'status'].map(lambda s: '  [routes]' if s == ROUTE else ('  [template]' if s == TEMPL else ('  [standby]' if s == STBY else '  [3dT only]')))
# --- scope ---
usk = set(us.k)
greek_files = {f for f, g in iv.groupby('file') if g.k.isin(usk).mean() > 0.5}
intl_cust = set(m[~m.file.isin(greek_files)].ax_cust) - set(m[m.file.isin(greek_files)].ax_cust)
if not ALL:
    d = d[d.file.isin(greek_files) | (d.file.isna() & ~d.ax_cust.isin(intl_cust))].copy()
    cw = cw[~cw.ax_cust.isin(intl_cust)]
scope = 'All invoices' if ALL else 'Greece: ' + ', '.join(sorted(greek_files))
gr = dict(zip('ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ', 'ABEZHIKMNOPTYX'))
def plate(s):
    if not isinstance(s, str): return ''
    s = ''.join(gr.get(c, c) for c in s.upper()); mm = re.search(r'([A-Z]{2,3})[\s\-]*(\d{3,4})', s)
    return mm.group(1) + mm.group(2) if mm else ''
d['p_td'] = d.unit.map(plate); d['p_ax'] = d.veh.map(plate)
o = d[(d.status == '3dT only') & (d.p_td != '')].reset_index()
xa = d[(d.status == 'AX only') & (d.p_ax != '')].reset_index()[['k', 'p_ax', 'ax_cust', 'veh']]
sw = o.merge(xa, left_on='p_td', right_on='p_ax', suffixes=('_3dT', '_AX'))
d['probable_swap'] = d.index.isin(set(sw.k_3dT) | set(sw.k_AX))
# --- second review: match on vehicle name (3dT Unit Name vs AX Αριθμός οχήματος), spaces and symbols removed ---
def nm(x):
    x = x if isinstance(x, str) else ''
    x = re.sub(r'[^0-9A-ZΑ-Ω]', '', x.upper())
    x = ''.join(gr.get(c, c) for c in x)
    return x if len(x) >= 5 else ''
d['n1'] = d.unit.map(nm)
d['n2'] = d.unit.map(lambda x: nm(re.sub(r'\(.*?\)', '', x)) if isinstance(x, str) else '')
d['a1'] = d.veh.map(nm)
noser = set(a[(a.k == '') & (a['Ιδιότητα Γρ.'] == 'ΧΡΕΩΣΗ') & ~a[C].isin(intl_cust if not ALL else set())]['Αριθμός οχήματος'].map(nm)) - {''}
ax_only_n = set(d[d.status == 'AX only'].a1) - {''}
ax_any_n = set(d[d.ax_cust.notna()].a1) - {''}
td_only_n = set(d[d.status == '3dT only'].n1) | set(d[d.status == '3dT only'].n2)
td_any_n = set(d[d.td_co.notna()].n1) | set(d[d.td_co.notna()].n2)
def review(r):
    if r.status == '3dT only':
        ns = {r.n1, r.n2} - {''}
        if ns & ax_only_n: return 'Same vehicle on an AX-only serial (device swapped)'
        if ns & ax_any_n: return 'Same vehicle billed in AX on another serial'
        if ns & noser: return 'Same vehicle billed in AX without a serial'
        return 'No vehicle match'
    if r.status == 'AX only':
        if r.a1 and r.a1 in td_only_n: return 'Same vehicle on a 3dT-only device (device swapped)'
        if r.a1 and r.a1 in td_any_n: return 'Same vehicle on another 3dT device'
        return 'No vehicle match'
    return ''
d['review2'] = d.apply(review, axis=1)
# A vehicle-name match counts as matched (same vehicle, device ID differs).
NAME = 'Matched by vehicle name'
NAME_TD = ['Same vehicle on an AX-only serial (device swapped)', 'Same vehicle billed in AX on another serial', 'Same vehicle billed in AX without a serial']
d.loc[(d.status == '3dT only') & d.review2.isin(NAME_TD), 'status'] = NAME
d.loc[(d.status == 'AX only') & (d.review2 == 'Same vehicle on a 3dT-only device (device swapped)'), 'status'] = NAME
# Break down what is left unexplained: is the whole 3dT company missing from AX, and is the unit active.
cos_in_ax = set(d[d.status.isin(['matched', NAME]) & d.td_co.notna()].td_co)
def unx(r):
    if r.status != '3dT only': return ''
    a1 = 'Company not billed in AX at all' if r.td_co not in cos_in_ax else 'Company is in AX, this device is missing'
    a2 = r.us_Status if isinstance(r.us_Status, str) else 'Not in unit status file'
    return a1 + ' | ' + a2
d['unexplained_group'] = d.apply(unx, axis=1)
d['region'] = d.file.map(lambda f: ('Greece ' if f in greek_files else 'Intl ') + f[8:13] if isinstance(f, str) else 'not on 3dT')
nl = a[(a.k == '') & (a['Ιδιότητα Γρ.'] == 'ΧΡΕΩΣΗ') & (ALL | ~a[C].isin(intl_cust))].groupby(C)['Αριθμός οχήματος'].nunique()
cust = d.groupby('customer').agg(ax_units=('ax_cust', 'count'), td_units=('td_co', 'count'),
    matched=('status', lambda s: (s == 'matched').sum()), td_only=('status', lambda s: (s == '3dT only').sum()), routes=('status', lambda s: (s == ROUTE).sum()), templates=('status', lambda s: (s == TEMPL).sum()), standby=('status', lambda s: (s == STBY).sum()), once=('status', lambda s: (s == ONCE).sum()), name_matched=('status', lambda s: (s == NAME).sum()),
    ax_only=('status', lambda s: (s == 'AX only').sum()), probable_swaps=('probable_swap', 'sum'),
    regions=('region', lambda s: ', '.join(sorted(set(s)))), td_names=('td_co', lambda s: ' | '.join(sorted(set(s.dropna())))[:200]))
cust['ax_vehicles_without_serial'] = nl.reindex(cust.index).fillna(0).astype(int)
cust['td_only_silent_90d'] = d[(d.status == '3dT only') & (d.days_silent > 90)].groupby('customer').size().reindex(cust.index).fillna(0).astype(int)
cust['gap_3dT_minus_AX'] = cust.td_only - cust.ax_only
cust['flag'] = 'OK'
cust.loc[cust.gap_3dT_minus_AX > 0, 'flag'] = '3dT bills more'
cust.loc[cust.gap_3dT_minus_AX < 0, 'flag'] = 'AX bills more'
cust.loc[(cust.gap_3dT_minus_AX == 0) & ((cust.td_only > 0) | (cust.ax_only > 0)), 'flag'] = 'Same count, different units'
cust.loc[(cust.flag == 'OK') & (cust.routes > 0), 'flag'] = ROUTE
cust.loc[(cust.flag == 'OK') & (cust.templates > 0), 'flag'] = TEMPL
cust.loc[(cust.flag == 'OK') & (cust.standby > 0), 'flag'] = STBY
cust.loc[(cust.flag == 'OK') & (cust.once > 0), 'flag'] = ONCE
cust.loc[(cust.flag == 'OK') & (cust.name_matched > 0), 'flag'] = NAME
cust = cust.sort_values(['td_only', 'ax_only'], ascending=False)
S = lambda q: int(q.sum())
summ = pd.DataFrame([['Scope', scope], ['3dT invoices', ', '.join(sorted(set(d.file.dropna())))], ['3dT billing month(s)', ', '.join(map(str, inv.file.unique().size * ['']) ) and 'see invoice sheet names'],
    ['AX file', os.path.basename(axf) + ' (first sheet)'], ['Unit status file', os.path.basename(usf)],
    ['3dT invoiced unique IMEIs', S(d.td_co.notna())], ['AX charged unique serials', S(d.ax_cust.notna())],
    ['Matched', S(d.status == 'matched')], ['3dT only', S(d.status == '3dT only')], ['AX only', S(d.status == 'AX only')],
    ['Probable device swaps (devices)', S(d.probable_swap)], ['3dT-only silent >90 days', S((d.status == '3dT only') & (d.days_silent > 90))],
    ['AX vehicles billed without serial (not comparable)', int(nl.sum())],
    [ROUTE + ' (devices)', S(d.status == ROUTE)], [TEMPL + ' (devices)', S(d.status == TEMPL)], [STBY + ' (devices)', S(d.status == STBY)], [ONCE + ' (devices)', S(d.status == ONCE)], [NAME + ' (3dT devices)', S((d.status == NAME) & d.td_co.notna())],
    ['Second review: 3dT only with a vehicle match in AX', S((d.status == '3dT only') & (d.review2 != 'No vehicle match'))],
    ['Second review: AX only with a vehicle match on 3dT', S((d.status == 'AX only') & (d.review2 != 'No vehicle match'))],
    ['Customers OK', S(cust.flag == 'OK')], [ROUTE + ' (customers)', S(cust.flag == ROUTE)],
    ['Customers with a gap', S(~cust.flag.isin(['OK', ROUTE, TEMPL, STBY, ONCE, NAME]))]], columns=['Metric', 'Value'])
summ = summ[summ.Metric != '3dT billing month(s)']
dev = d.reset_index().rename(columns={'k': 'IMEI/SERIAL', 'td_co': '3dT company', 'ax_cust': 'AX billing customer', 'unit': '3dT unit name',
                                      'veh': 'AX vehicle', 'svc': '3dT services', 'ah': '3dT active hours', 'file': '3dT invoice'})
dev = dev[['IMEI/SERIAL', 'status', 'customer', 'region', '3dT invoice', '3dT company', '3dT unit name', '3dT services', '3dT active hours',
           'AX billing customer', 'ax_code', 'AX vehicle', 'product', 'grp', 'us_Status', 'us_Last Data Elapsed', 'days_silent', 'probable_swap', 'review2']].sort_values(['status', 'customer'])
with pd.ExcelWriter(out, engine='openpyxl') as w:
    summ.to_excel(w, sheet_name='Summary', index=False)
    pd.crosstab(d.region, d.status, margins=True, margins_name='Total').to_excel(w, sheet_name='By region')
    cust.reset_index().to_excel(w, sheet_name='By customer', index=False)
    dev.to_excel(w, sheet_name='Device detail', index=False)
    sw[['k_3dT', 'unit', 'td_co', 'k_AX', 'veh_AX', 'ax_cust_AX', 'p_td']].to_excel(w, sheet_name='Probable swaps', index=False)
    cw.to_excel(w, sheet_name='Customer name map', index=False)
    for ws in w.book.worksheets:
        ws.freeze_panes = 'A2'; ws.auto_filter.ref = ws.dimensions
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(45, max(10, max(len(str(c.value or '')) for c in col[:200]) + 2))
print(summ.to_string(index=False))

# --- dashboard feeds (CSV next to the workbook) ---
gf = sorted(greek_files)[0] if greek_files else sorted(set(inv.file))[0]
month_name = pd.ExcelFile(glob.glob(os.path.join(root, 'G4S Mobility - 3dTracking Invoices', gf))[0]).sheet_names[0]
month = pd.to_datetime('1 ' + month_name, errors='coerce')
month = month.strftime('%Y-%m') if pd.notna(month) else month_name
base = os.path.splitext(out)[0]
row = {'month': month, 'td_units': S(d.td_co.notna()), 'ax_units': S(d.ax_cust.notna()), 'matched': S(d.status == 'matched'),
       'td_only': S(d.status == '3dT only'), 'ax_only': S(d.status == 'AX only'), 'routes': S(d.status == ROUTE), 'templates': S(d.status == TEMPL), 'standby': S(d.status == STBY), 'once': S(d.status == ONCE), 'name_matched': S((d.status == NAME) & d.td_co.notna()), 'probable_swaps': S(d.probable_swap), 'td_only_name_match': S((d.status == '3dT only') & (d.review2 != 'No vehicle match')), 'ax_only_name_match': S((d.status == 'AX only') & (d.review2 != 'No vehicle match')),
       'td_only_silent_90d': S((d.status == '3dT only') & (d.days_silent > 90)), 'ax_vehicles_without_serial': int(nl.sum()),
       'customers_ok': S(cust.flag == 'OK'), 'customers_gap': S(~cust.flag.isin(['OK', ROUTE, TEMPL, STBY, ONCE, NAME])), 'customers_routes': S(cust.flag == ROUTE)}
hist = os.path.join(os.path.dirname(out), 'dash_history.csv')
h = pd.read_csv(hist, dtype={'month': str}) if os.path.exists(hist) else pd.DataFrame()
h = pd.concat([h[h.month != month] if len(h) else h, pd.DataFrame([row])]).sort_values('month')
h.to_csv(hist, index=False)
cg = cust[cust.flag != 'OK'].reset_index()[['customer', 'td_names', 'ax_units', 'td_units', 'matched', 'td_only', 'routes', 'templates', 'standby', 'once', 'name_matched', 'ax_only',
      'probable_swaps', 'td_only_silent_90d', 'gap_3dT_minus_AX', 'flag']]
cg.insert(0, 'month', month); cg.to_csv(os.path.join(os.path.dirname(out), 'dash_customers.csv'), index=False)
dv = d[d.status != 'matched'].reset_index()[['k', 'status', 'customer', 'td_co', 'unit', 'veh', 'svc', 'us_Status', 'days_silent', 'probable_swap', 'review2', 'unexplained_group']]
dv.columns = ['imei', 'side', 'customer', 'td_company', 'td_unit', 'ax_vehicle', 'td_services', 'unit_status', 'days_silent', 'probable_swap', 'second_review', 'unexplained_group']
dv['days_silent'] = dv.days_silent.astype('Int64')
_u = us.drop_duplicates('k').set_index('k')
dv['product_info'] = dv.imei.map(_u['Product Info'].fillna('').astype(str).str.strip().str.upper().replace('', '(blank)'))
dv['unit_model'] = dv.imei.map(_u['Unit Model'].fillna('').astype(str).str.strip())
dv['sim'] = dv.imei.map(_u['Unit SIM'].fillna('').astype(str).str.strip())
_cd = _u['Created Date'].fillna('').astype(str).str.strip()
_iso = _cd.str.match(r'^\d{4}-\d{2}-\d{2}')
_cdt = pd.Series(pd.NaT, index=_cd.index, dtype='datetime64[ns]')
_cdt[_iso] = pd.to_datetime(_cd[_iso].str[:10], format='%Y-%m-%d', errors='coerce')
_cdt[~_iso & (_cd != '')] = pd.to_datetime(_cd[~_iso & (_cd != '')].str[:10], format='%d/%m/%Y', errors='coerce')
dv['created'] = dv.imei.map(_cdt.dt.strftime('%Y-%m-%d'))
dv.insert(0, 'month', month); dv.to_csv(os.path.join(os.path.dirname(out), 'dash_devices.csv'), index=False)
print('dashboard feeds written for', month)

# --- service split feed: unique devices per 3dTracking Service Name, by reconciliation status ---
sv = inv[inv.k.isin(d.index)][['k', 'Service Name']].drop_duplicates()
sv['status'] = sv.k.map(d.status)
sv['grp'] = sv.status.map(lambda s: 'matched' if s in ('matched', NAME) else ('unbilled' if s == '3dT only' else 'excluded'))
svc = sv.groupby('Service Name').agg(devices=('k', 'nunique')).join(
    sv.pivot_table(index='Service Name', columns='grp', values='k', aggfunc='nunique', fill_value=0)).reset_index()
for c in ['matched', 'unbilled', 'excluded']:
    if c not in svc: svc[c] = 0
svc = svc.rename(columns={'Service Name': 'service'}).sort_values('devices', ascending=False)
svc.insert(0, 'month', month); svc[['month', 'service', 'devices', 'matched', 'unbilled', 'excluded']].to_csv(os.path.join(os.path.dirname(out), 'dash_services.csv'), index=False)
print(svc.to_string(index=False))

# --- unexplained breakdown feeds ---
un = d[d.status == '3dT only'].copy()
un['grp1'] = un.unexplained_group.str.split(' \\| ').str[0]; un['grp2'] = un.unexplained_group.str.split(' \\| ').str[1]
ub = un.groupby(['grp1', 'grp2']).size().reset_index(name='devices'); ub.insert(0, 'month', month)
ub.to_csv(os.path.join(os.path.dirname(out), 'dash_unexplained.csv'), index=False)
uc = un.groupby('td_co').agg(devices=('td_co', 'size'), active=('us_Status', lambda s: (s == 'Active').sum()),
                             inactive=('us_Status', lambda s: (s == 'Inactive').sum()),
                             in_ax=('grp1', lambda s: 'Yes' if (s == 'Company is in AX, this device is missing').any() else 'No')).reset_index().sort_values('devices', ascending=False)
uc.insert(0, 'month', month); uc.rename(columns={'td_co': 'company'}).to_csv(os.path.join(os.path.dirname(out), 'dash_unexplained_cos.csv'), index=False)
print(ub.to_string(index=False)); print(uc.head(12).to_string(index=False))

# --- active units on the platform that nobody invoices and no earlier category covers ---
au = us[(us.Status.fillna('').str.strip() == 'Active') & (us.k != '')].drop_duplicates('k').copy()
for c in ['Company', 'Unit Name', 'Unit Group', 'Product Type', 'Make', 'Unit Model', 'Tags', 'Date Allocated', 'Created Date']:
    au[c] = au[c].fillna('').astype(str).str.strip()
charged = set(axu.index)
nc_only = set(a[(a['Ιδιότητα Γρ.'] != 'ΧΡΕΩΣΗ') & (a.k != '')].k) - charged
cand = au[~au.k.isin(inv_all_k) & ~au.k.isin(charged)].copy()
co = cand.Company.str.strip()
rule = pd.Series('', index=cand.index)
rule[co.str.contains(ROUTES, case=False, regex=True)] = ROUTE
rule[co.str.contains(ONCE_PAT, case=False, regex=True)] = ONCE
rule[co.str.upper().str.match(STBY_PAT)] = STBY
rule[co.str.contains('template', case=False)] = TEMPL
rule[co.str.upper().isin(IGNORE_COS)] = 'Disregarded company'
cand['n1'] = cand['Unit Name'].map(nm); cand['n2'] = cand['Unit Name'].map(lambda x: nm(re.sub(r'\(.*?\)', '', x)))
ax_veh_serial = set(d[d.ax_cust.notna()].a1) - {''}
def cls(i, r):
    if rule[i]: return 'Covered by an existing rule: ' + rule[i]
    ns = {r.n1, r.n2} - {''}
    if ns & ax_veh_serial: return 'Vehicle name is billed in AX under another serial'
    if ns & noser: return 'Vehicle name is billed in AX without a serial'
    if r.k in nc_only: return 'AX line exists but is not charged'
    return 'Not invoiced anywhere'
cand['finding'] = [cls(i, r) for i, r in cand.iterrows()]
act = cand[~cand.finding.str.startswith('Covered')][['k', 'Company', 'Unit Name', 'Unit Group', 'Product Type', 'Make', 'Unit Model', 'Tags', 'Date Allocated', 'finding']]
act.columns = ['imei', 'company', 'unit_name', 'unit_group', 'product_type', 'make', 'unit_model', 'tags', 'date_allocated', 'finding']
act.insert(0, 'month', month); act.to_csv(os.path.join(os.path.dirname(out), 'dash_active.csv'), index=False)
tot = pd.DataFrame([{'month': month, 'active_units': len(au), 'active_on_3dt_invoice': int(au.k.isin(inv_all_k).sum()),
                     'active_in_ax_charged': int(au.k.isin(charged).sum()), 'active_not_on_invoice': int((~au.k.isin(inv_all_k)).sum()),
                     'not_on_invoice_in_ax': int((~au.k.isin(inv_all_k) & au.k.isin(charged)).sum()), 'active_not_invoiced': len(cand),
                     'covered_by_rule': int(cand.finding.str.startswith('Covered').sum()), 'new_findings': len(act)}])
tot.to_csv(os.path.join(os.path.dirname(out), 'dash_active_totals.csv'), index=False)
print(tot.T.to_string()); print(act.finding.value_counts().to_string())
print(act.groupby('company').size().sort_values(ascending=False).head(12).to_string())
print(act.product_type.value_counts().head(8).to_string())

cats = ['Covered by an existing rule: ' + r for r in ['Disregarded company', ROUTE, ONCE, STBY, TEMPL]] + ['Vehicle name is billed in AX under another serial', 'Vehicle name is billed in AX without a serial', 'AX line exists but is not charged', 'Not invoiced anywhere']
fc = cand.finding.value_counts()
pd.DataFrame({'month': month, 'finding': cats, 'devices': [int(fc.get(c, 0)) for c in cats]}).to_csv(os.path.join(os.path.dirname(out), 'dash_active_findings.csv'), index=False)

# --- breakdown per Product Info (unit status export) ---
pi = us.drop_duplicates('k').set_index('k')['Product Info'].fillna('').astype(str).str.strip().str.upper().replace('', '(blank)')
dd = d[d.td_co.notna()].copy()
dd['product_info'] = dd.index.map(lambda k: pi.get(k, 'Not in unit status file'))
st = {'matched': 'matched_id', NAME: 'matched_name', ROUTE: 'routes', ONCE: 'once', STBY: 'standby', TEMPL: 'templates', '3dT only': 'unexplained'}
pt = dd.assign(c=dd.status.map(st)).pivot_table(index='product_info', columns='c', values='td_co', aggfunc='size', fill_value=0)
for c in st.values():
    if c not in pt: pt[c] = 0
pt['invoiced'] = pt[list(st.values())].sum(axis=1)
au['product_info'] = au.k.map(pi)
pt['active_units'] = au.groupby('product_info').size().reindex(pt.index).fillna(0).astype(int)
pt['active_not_on_invoice'] = au[~au.k.isin(inv_all_k)].groupby('product_info').size().reindex(pt.index).fillna(0).astype(int)
extra = sorted(set(au.product_info) - set(pt.index))
for e in extra:
    pt.loc[e] = 0; pt.loc[e, 'active_units'] = int((au.product_info == e).sum()); pt.loc[e, 'active_not_on_invoice'] = int(((au.product_info == e) & ~au.k.isin(inv_all_k)).sum())
pt = pt.reset_index().rename(columns={'index': 'product_info'}).sort_values('invoiced', ascending=False)
pt.insert(0, 'month', month)
pt[['month', 'product_info', 'invoiced', 'matched_id', 'matched_name', 'routes', 'once', 'standby', 'templates', 'unexplained', 'active_units', 'active_not_on_invoice']].to_csv(os.path.join(os.path.dirname(out), 'dash_products.csv'), index=False)
print(pt.to_string(index=False))
