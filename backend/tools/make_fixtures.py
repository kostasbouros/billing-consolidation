"""Build anonymised test fixtures from the three real source files.

Usage (run with python -I so nothing next to the data files is imported):
    python -I make_fixtures.py <invoice.xlsx> <ax.xlsx> <unit_listing.xlsx> <out_dir> [--seed N]

Writes invoice_3dt.xlsx, ax.xlsx, unit_listing.xlsx and manifest.csv to out_dir.
Without --seed the fake values come from a fresh random secret, so they can't be traced back.

What it keeps: sheet names, header rows (unit listing rows 1-3 and the merged title cells),
header text, column order, cell types and number formats, every row of each chosen device
in all three files (both AX sheets), and the company names that match a billing rule.

What it replaces, consistently across the three files:
- IMEI / SERIAL / Identifier: same fake value everywhere, same length, digits stay digits
  (letters stay letters for the few alphanumeric serials), first two characters kept.
- SIM (AX SIM, listing Unit SIM, Sim Code): '+' and the first 4 digits kept, rest replaced.
- Names, plates, unit names, project names, job numbers, tags, notes: token by token.
  Letter runs and digit runs are mapped separately, so 'ΙΚΑ-1234' and 'ΙΚΑ 1234 (x)' still give
  the same vehicle key. Greek letters stay Greek, Latin stay Latin, Greek letters that look Latin
  map to letters that also look Latin, and spaces, dashes and brackets stay where they are.
  A digit run that is a device ID (an IMEI in brackets in a unit name) gets the device's fake ID.
- Customer codes, agreement numbers, contract and project codes, invoice codes: digits replaced
  per value, separators and letter prefixes kept.
Blanked: every cost and price column, customer balance, email, email2, staff columns other than
Διευθυντής (which is replaced as a name), VIN replaced.
"""
import sys, re, random, secrets, csv, os, collections
import openpyxl
from openpyxl.utils import get_column_letter

args = [a for a in sys.argv[1:] if not a.startswith('--')]
INV_F, AX_F, US_F, OUT = args[:4]
seed = int(sys.argv[sys.argv.index('--seed') + 1]) if '--seed' in sys.argv else secrets.randbits(64)
rng = random.Random(seed)
os.makedirs(OUT, exist_ok=True)

# ---------------------------------------------------------------- rules (names kept as-is)
ROUTES = r'^DTS$|^APM TRANSPORT|ARCESE|^EB ROAD CARGO|^EUROHUB PHARMA|^GEORGI GMBH|^HELLENIC CONTAINER|^MARYMANTES|^TRANSCOM-? ?PHARMA|^XPO'
ONCE = r'ΔΕΔΔΗΕ ΓΕΝΝΗΤΡΙΕΣ|DEDDIE'
STBY = r'^((WU[CM]|MOTOREX|MOTOVINIOS|NIKOLAKOPOULOI|PADDOCK|PETSAS|MOTOBOX)#|MOTOBOX MOTO|MOTODIRECT|MOTODROMOS|MOTOHALL|MOTOTREND)'
IGNORE = {'G4S', 'G4S DEMO COMPANY'}


def rule_of(name):
    s = (name or '').strip()
    if not s:
        return ''
    if s.upper() in IGNORE: return 'disregard'
    if re.search(ROUTES, s, re.I): return 'routes'
    if re.search(ONCE, s, re.I): return 'once'
    if re.match(STBY, s.upper()): return 'standby'
    if re.search('template', s, re.I): return 'template'
    return ''


# ---------------------------------------------------------------- normalisation (same as monthly_recon.py)
def key(v):
    return re.sub(r'\s+', '', str(v).strip().upper()) if v is not None else ''


GR2LAT = dict(zip('ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ', 'ABEZHIKMNOPTYX'))
LAT2GR = {v: k for k, v in GR2LAT.items()}


def nm(x):
    x = x if isinstance(x, str) else ''
    x = re.sub(r'[^0-9A-ZΑ-Ω]', '', x.upper())
    x = ''.join(GR2LAT.get(c, c) for c in x)
    return x if len(x) >= 5 else ''


def vkeys(unit_name):
    if not isinstance(unit_name, str): return set()
    return {nm(unit_name), nm(re.sub(r'\(.*?\)', '', unit_name))} - {''}


# ---------------------------------------------------------------- pseudonymiser
LOOK = 'ABEZHIKMNOPTXY'            # Latin letters with a Greek twin
LAT_OTHER = 'CDFGJLQRSUVW'
GR_OTHER = 'ΓΔΘΛΞΠΣΦΨΩ'
DIG = '0123456789'


class Pseudo:
    def __init__(self, real_ids):
        self.real_ids = real_ids
        self.ids, self.ids_used = {}, set()
        self.sims, self.tokens, self.codes = {}, {}, {}
        self.accent = {}

    # device IDs -------------------------------------------------------
    def fake_id(self, k):
        if not k: return ''
        if k not in self.ids:
            keep = 2 if len(k) >= 6 else 0
            while True:
                f = k[:keep] + ''.join(rng.choice(DIG) if c.isdigit() else (rng.choice(LOOK + LAT_OTHER) if c.isalpha() else c) for c in k[keep:])
                if f != k and f not in self.ids_used and f not in self.real_ids:
                    break
            self.ids[k] = f; self.ids_used.add(f)
        return self.ids[k]

    def id_cell(self, v):
        if v is None: return None
        s = str(v); k = key(s)
        if not k: return v
        f = iter(self.fake_id(k)); out = []
        for c in s:
            if c.isspace(): out.append(c)
            else:
                n = next(f); out.append(n.lower() if c.islower() else n)
        return ''.join(out)

    # SIMs -------------------------------------------------------------
    def sim_cell(self, v):
        if v is None: return None
        s = str(v); d = re.sub(r'\D', '', s)
        if not d: return v
        if d not in self.sims:
            self.sims[d] = d[:4] + ''.join(rng.choice(DIG) for _ in d[4:])
        f = iter(self.sims[d])
        return ''.join(next(f) if c.isdigit() else c for c in s)

    # names, plates ----------------------------------------------------
    def _letter_token(self, t):          # t is upper-case, Greek lookalikes already Latin
        k = ('L', t)
        if k not in self.tokens:
            self.tokens[k] = ''.join(rng.choice(LOOK) if (c in LOOK or c in LAT_OTHER) else rng.choice(GR_OTHER) for c in t)
        return self.tokens[k]

    def _digit_token(self, t):
        if t in self.real_ids:
            return self.fake_id(t)
        k = ('D', t)
        if k not in self.tokens:
            self.tokens[k] = ''.join(rng.choice(DIG) for _ in t)
        return self.tokens[k]

    @staticmethod
    def _is_letter(c):
        u = c.upper()
        return len(u) == 1 and (('A' <= u <= 'Z') or ('Α' <= u <= 'Ω'))

    def text(self, v):
        if v is None or not isinstance(v, str) or not v.strip():
            return v
        out, i, n = [], 0, len(v)
        while i < n:
            c = v[i]
            if self._is_letter(c):
                j = i
                while j < n and self._is_letter(v[j]): j += 1
                raw = v[i:j]
                norm = ''.join(GR2LAT.get(ch.upper(), ch.upper()) for ch in raw)
                fake = self._letter_token(norm)
                for rc, fc in zip(raw, fake):
                    greek = 'Α' <= rc.upper() <= 'Ω'
                    o = (LAT2GR[fc] if fc in LAT2GR else fc) if greek else fc
                    if greek and fc in GR_OTHER: o = fc
                    out.append(o.lower() if rc.islower() and rc != rc.upper() else o)
                i = j
            elif c.isdigit():
                j = i
                while j < n and v[j].isdigit(): j += 1
                out.append(self._digit_token(v[i:j])); i = j
            elif c.isalpha():                 # accented / other letters: fixed per-letter swap
                if c not in self.accent:
                    pool = 'άέήίόύώ' if c.islower() else 'ΆΈΉΊΌΎΏ'
                    self.accent[c] = rng.choice(pool) if '\u0370' <= c <= '\u03ff' or '\u1f00' <= c <= '\u1fff' else rng.choice('xq')
                out.append(self.accent[c]); i += 1
            else:
                out.append(c); i += 1
        return ''.join(out)

    def company(self, v):
        return v if rule_of(v if isinstance(v, str) else '') else self.text(v)

    # codes ------------------------------------------------------------
    def code(self, family, v):
        if v is None or str(v).strip() == '': return v
        s = str(v); k = (family, s)
        if k not in self.codes:
            # keep everything up to and including the first separator, replace the digits after it
            m = re.match(r'^([^-_]*[-_])?(.*)$', s)
            head, tail = (m.group(1) or ''), m.group(2)
            self.codes[k] = head + ''.join(rng.choice(DIG) if c.isdigit() else c for c in tail)
        return self.codes[k]


# ---------------------------------------------------------------- load
def load(path):
    return openpyxl.load_workbook(path)


print('loading...', flush=True)
wi, wa, wu = load(INV_F), load(AX_F), load(US_F)


def rows(ws, header_row):
    head = [c.value for c in ws[header_row]]
    data = [r for r in ws.iter_rows(min_row=header_row + 1)]
    return head, data


inv_ws = wi.worksheets[0]
inv_head, inv_rows = rows(inv_ws, 1)
IH = {h: i for i, h in enumerate(inv_head)}
ax_sheets = []
for ws in wa.worksheets:
    h, d = rows(ws, 1)
    ax_sheets.append((ws, h, d))
AXH = {}
for i, h in enumerate(ax_sheets[0][1]):
    AXH.setdefault(h, []).append(i)            # 'Περιγραφή' twice
us_ws = wu.worksheets[0]
us_head, us_rows = rows(us_ws, 4)
UH = {h: i for i, h in enumerate(us_head)}
for ws, h, _ in ax_sheets:
    assert h == ax_sheets[0][1], 'AX sheets have different headers'

A = lambda name, n=0: AXH[name][n]
V = lambda r, i: r[i].value

# ---------------------------------------------------------------- index the real data
inv_by_k = collections.defaultdict(list); inv_blank = []
for r in inv_rows:
    k = key(V(r, IH['IMEI']))
    (inv_by_k[k].append(r) if k else inv_blank.append(r))
ax_by_k = collections.defaultdict(list); ax_blank = []
for si, (ws, h, d) in enumerate(ax_sheets):
    for r in d:
        k = key(V(r, A('SERIAL')))
        (ax_by_k[k].append((si, r)) if k else ax_blank.append((si, r)))
us_by_k = collections.defaultdict(list); us_blank = []
for r in us_rows:
    k = key(V(r, UH['Identifier']))
    (us_by_k[k].append(r) if k else us_blank.append(r))

CH = 'ΧΡΕΩΣΗ'
inv_k = set(inv_by_k)
charged = {k for k, rs in ax_by_k.items() if any(V(r, A('Ιδιότητα Γρ.')) == CH for _, r in rs)}
ax_any = set(ax_by_k)
us_k = set(us_by_k)
real_ids = inv_k | ax_any | us_k
inv_co = {k: (V(rs[-1], IH['Company']) or '').strip() for k, rs in inv_by_k.items()}
us_status = {k: (V(rs[0], UH['Status']) or '').strip() for k, rs in us_by_k.items()}
sheets_of = {k: {si for si, _ in rs} for k, rs in ax_by_k.items()}
import datetime as dt


def ended(r, before):
    e = V(r, A('Λήξη Υπηρεσίας'))
    return isinstance(e, dt.datetime) and e.year > 1900 and e < before


NOV1, DEC1 = dt.datetime(2026, 11, 1), dt.datetime(2026, 12, 1)
ended_oct = {k for k, rs in ax_by_k.items() if any(V(r, A('Ιδιότητα Γρ.')) == CH and ended(r, NOV1) for _, r in rs)}
ended_nov = {k for k, rs in ax_by_k.items() if any(V(r, A('Ιδιότητα Γρ.')) == CH and ended(r, DEC1) and not ended(r, NOV1) for _, r in rs)}
two_cust = {k for k, rs in ax_by_k.items() if len({V(r, A('Κωδ.Πελ.Τιμ.')) for _, r in rs if V(r, A('Ιδιότητα Γρ.')) == CH}) > 1}
td_only = {k for k in inv_k - charged if not rule_of(inv_co[k])}
ax_veh = collections.defaultdict(set)              # vehicle key -> AX serial keys ('' for no serial)
for k, rs in ax_by_k.items():
    for _, r in rs:
        if V(r, A('Ιδιότητα Γρ.')) == CH:
            n = nm(V(r, A('Αριθμός οχήματος')))
            if n: ax_veh[n].add(k)
ax_veh_noser = collections.defaultdict(list)
for si, r in ax_blank:
    if V(r, A('Ιδιότητα Γρ.')) == CH:
        n = nm(V(r, A('Αριθμός οχήματος')))
        if n: ax_veh_noser[n].append((si, r))
td_unit = {k: V(rs[0], IH['Unit Name']) for k, rs in inv_by_k.items()}
td_only_vmatch = [k for k in sorted(td_only) if vkeys(td_unit[k]) & (set(ax_veh) | set(ax_veh_noser))]

# ---------------------------------------------------------------- choose devices
chosen = collections.defaultdict(set)    # real key -> kinds
extra_ax_rows, extra_inv_rows, extra_us_rows = [], [], []


def pick(kind, pool, n):
    pool = sorted(set(pool) - set(chosen))
    for k in rng.sample(pool, min(n, len(pool))):
        chosen[k].add(kind)


pick('invoice_and_ax', (inv_k & charged) - {k for k in inv_k if rule_of(inv_co[k])}, 80)
pick('invoice_only', td_only - ax_any, 20)
for rule, n in [('routes', 4), ('template', 3), ('standby', 4), ('once', 2)]:
    pick('invoice_only_rule_' + rule, [k for k in inv_k - charged if rule_of(inv_co[k]) == rule], n)
pick('ax_only', charged - inv_k, 15)
pick('both_ax_sheets', [k for k in inv_k & charged if len(sheets_of[k]) > 1], 12)
pick('ax_line_ended_before_2026-11-01', ended_oct, 6)
pick('ax_line_ended_in_2026-11', ended_nov, 3)
# 'G4S' (exact) is not on the November invoice; it is in the unit listing (Active units the
# active-units check disregards), so take it from there when the invoice has none.
us_co = {k: (V(rs[0], UH['Company']) or '').strip() for k, rs in us_by_k.items()}
pick('company_G4S', [k for k in inv_k if inv_co[k].upper() == 'G4S'] or [k for k in us_k if us_co[k].upper() == 'G4S'], 3)
pick('company_G4S_DEMO', [k for k in inv_k if inv_co[k].upper() == 'G4S DEMO COMPANY'], 2)
pick('duplicate_identifier', [k for k, rs in us_by_k.items() if len(rs) > 1], 5)
pick('inactive_unit_on_invoice', [k for k in inv_k if us_status.get(k) == 'Inactive'], 8)
pick('invoiced_not_in_listing', inv_k - us_k, 5)
pick('active_unit_billed_nowhere', [k for k in us_k - inv_k - charged if us_status.get(k) == 'Active'], 8)
pick('serial_two_billing_customers', two_cust, 4)
pick('ax_no_charge_only', ax_any - charged, 3)
vm = rng.sample(td_only_vmatch, min(8, len(td_only_vmatch)))
for k in vm:
    chosen[k].add('td_only_vehicle_matches_ax')
    for n in vkeys(td_unit[k]):
        for p in ax_veh.get(n, ()):
            chosen[p].add('ax_partner_of_vehicle_match')
        extra_ax_rows.extend(ax_veh_noser.get(n, []))
# AX lines with no serial (vehicles billed without a device ID)
nos = [x for x in ax_blank if V(x[1], A('Ιδιότητα Γρ.')) == CH and x not in extra_ax_rows]
extra_ax_rows.extend(rng.sample(nos, 5))
extra_inv_rows = list(inv_blank)                    # every blank-IMEI invoice row
extra_us_rows = rng.sample(us_blank, min(2, len(us_blank)))

sel = set(chosen)
print('devices chosen:', len(sel))

# ---------------------------------------------------------------- write
P = Pseudo(real_ids)


def copy_dims(src, dst):
    for col, d in src.column_dimensions.items():
        dst.column_dimensions[col].width = d.width
    dst.freeze_panes = src.freeze_panes


def write_row(dst, r_out, src_cells, transform):
    for ci, c in enumerate(src_cells, 1):
        v = transform(ci - 1, c.value)
        cell = dst.cell(row=r_out, column=ci, value=v)
        cell.number_format = c.number_format


INV_BLANK = {'Service Cost', 'Address', 'Cost', 'Active Service Cost', 'Active Address Cost', 'Total Cost'}


def t_inv(i, v):
    h = inv_head[i]
    if h in INV_BLANK: return None
    if h == 'IMEI': return P.id_cell(v)
    if h == 'Unit Name': return P.text(v)
    if h == 'Company': return P.company(v)
    return v


AX_BLANK = {'Τιμή', 'Έκπτωση Fix', 'Σύνολο', 'Υπόλοιπο Πελάτη', 'email', 'email2', 'Διαχειριστής', 'Υπεύθυνος', 'Εργαζόμενος'}
AX_CODE = {'Κωδ Σύμβασης': 'contract', 'Έργο Κωδικός': 'project', 'Κωδ.Πελ.': 'customer', 'Κωδ.Πελ.Τιμ.': 'customer',
           'Συμφωνία': 'agreement', 'Κωδ.Τελ.Τιμ.': 'invoice'}
AX_NAME = {'Πελάτης Τιμολόγησης', 'Έργο Όνομα'}
AX_TEXT = {'Job Number', 'Αριθμός οχήματος', 'Διευθυντής'}
ax_head = ax_sheets[0][1]
DESC_VEHICLE = AXH['Περιγραφή'][0]                 # first Περιγραφή = vehicle description; second = service (kept)


def t_ax(i, v):
    h = ax_head[i]
    if h in AX_BLANK: return None
    if h in AX_CODE: return P.code(AX_CODE[h], v)
    if h in AX_NAME: return P.company(v)
    if h in AX_TEXT or i == DESC_VEHICLE: return P.text(v)
    if h == 'SERIAL': return P.id_cell(v)
    if h == 'SIM': return P.sim_cell(v)
    return v


US_TEXT = {'Unit Name', 'Unit Group', 'Tags', 'TCP', 'test', 'test2', 'Notes', 'Information', 'Color', 'Model_1712069', 'Model_1712070'}


def t_us(i, v):
    h = us_head[i]
    if h == 'Company': return P.company(v)
    if h == 'Identifier': return P.id_cell(v)
    if h in ('Unit SIM', 'Sim Code'): return P.sim_cell(v)
    if h == 'VIN': return P.code('vin', v) if v else v
    if h in US_TEXT: return P.text(v)
    return v


# map device IDs first so digit runs inside names reuse them
for k in sorted(sel):
    P.fake_id(k)

out = openpyxl.Workbook(); out.remove(out.active)
ws = out.create_sheet(inv_ws.title); copy_dims(inv_ws, ws)
for ci, c in enumerate(inv_ws[1], 1):
    ws.cell(row=1, column=ci, value=c.value).number_format = c.number_format
keep = {id(r) for k in sel for r in inv_by_k.get(k, [])} | {id(r) for r in extra_inv_rows}
ro = 2
for r in inv_rows:
    if id(r) in keep:
        write_row(ws, ro, r, t_inv); ro += 1
out.save(os.path.join(OUT, 'invoice_3dt.xlsx'))
print('invoice rows', ro - 2)

out = openpyxl.Workbook(); out.remove(out.active)
keep = {id(r) for k in sel for _, r in ax_by_k.get(k, [])} | {id(r) for _, r in extra_ax_rows}
for src, head, data in ax_sheets:
    ws = out.create_sheet(src.title); copy_dims(src, ws)
    for ci, c in enumerate(src[1], 1):
        ws.cell(row=1, column=ci, value=c.value).number_format = c.number_format
    ro = 2
    for r in data:
        if id(r) in keep:
            write_row(ws, ro, r, t_ax); ro += 1
    print('ax sheet', src.title, 'rows', ro - 2)
out.save(os.path.join(OUT, 'ax.xlsx'))

out = openpyxl.Workbook(); out.remove(out.active)
ws = out.create_sheet(us_ws.title); copy_dims(us_ws, ws)
# The real export writes the title text into every cell of the merged range (and '' on row 3).
# Read those rows in read-only mode to get the stored values, write them all, then register the
# merged ranges without clearing the covered cells, so a parser sees exactly what the real file has.
from openpyxl.worksheet.cell_range import CellRange
_ro = openpyxl.load_workbook(US_F, read_only=True).worksheets[0]
for rr, vals in enumerate(_ro.iter_rows(min_row=1, max_row=4, values_only=True), 1):
    for ci, v in enumerate(vals, 1):
        ws.cell(row=rr, column=ci, value=v).number_format = us_ws.cell(row=rr, column=ci).number_format
for m in us_ws.merged_cells.ranges:
    if m.max_row <= 4:
        ws.merged_cells.add(CellRange(str(m)))
keep = {id(r) for k in sel for r in us_by_k.get(k, [])} | {id(r) for r in extra_us_rows}
ro = 5
for r in us_rows:
    if id(r) in keep:
        write_row(ws, ro, r, t_us); ro += 1
out.save(os.path.join(OUT, 'unit_listing.xlsx'))
print('listing rows', ro - 5)

with open(os.path.join(OUT, 'manifest.csv'), 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    w.writerow(['device_key', 'kinds', 'on_invoice', 'ax_charged', 'ax_sheets', 'in_listing'])
    for k in sorted(sel, key=lambda k: P.ids[k]):
        w.writerow([P.ids[k], ';'.join(sorted(chosen[k])), k in inv_k, k in charged,
                    '+'.join(ax_sheets[s][0].title for s in sorted(sheets_of.get(k, ()))), k in us_k])
    w.writerow([])
    w.writerow(['# extra rows with no device key: invoice blank-IMEI rows', len(extra_inv_rows)])
    w.writerow(['# extra rows with no device key: AX blank-SERIAL rows', len(extra_ax_rows)])
    w.writerow(['# extra rows with no device key: listing blank-Identifier rows', len(extra_us_rows)])

# private check data for verify step (real keys -> fake keys), written outside OUT and deleted afterwards
if '--check' in sys.argv:
    import json
    json.dump({'ids': P.ids, 'chosen': {k: sorted(v) for k, v in chosen.items()}},
              open(sys.argv[sys.argv.index('--check') + 1], 'w'))
print('done')
