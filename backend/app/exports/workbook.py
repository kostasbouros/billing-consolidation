"""The xlsx export: today's Reconciliation_YYYY-MM_<Region>.xlsx sheets and headers, filled from
the engine's device rows (Phase 4 spec). Pure: devices in, an openpyxl Workbook out.

Owner's choices: cells use the engine's outcome names (so the By region outcome columns are the
engine's names), and columns the engine does not produce stay as headers with empty cells:
'3dT active hours', 'grp' and, per customer, 'ax_vehicles_without_serial'. No euro fields.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from openpyxl import Workbook
from openpyxl.worksheet.worksheet import Worksheet

from app.recon.engine import DeviceResult, Outcome, plate, roll_up
from app.recon.period import Period

NOT_ON_3DT = "not_on_3dt"
LEFT_OUT = Outcome.INACTIVE_NOT_BILLED  # in Device detail and one Summary line only (ADR 0015)
OUTCOMES = [o.value for o in Outcome if o is not LEFT_OUT]
BY_REGION = ["region", *OUTCOMES, "Total"]
SUMMARY = ["Metric", "Value"]
BY_CUSTOMER = [
    "customer",
    "ax_units",
    "td_units",
    "matched",
    "td_only",
    "routes",
    "templates",
    "standby",
    "once",
    "name_matched",
    "ax_only",
    "probable_swaps",
    "regions",
    "td_names",
    "ax_vehicles_without_serial",
    "td_only_silent_90d",
    "gap_3dT_minus_AX",
    "flag",
    "own_category",
]
DEVICE_DETAIL = [
    "IMEI/SERIAL",
    "status",
    "customer",
    "region",
    "3dT invoice",
    "3dT company",
    "3dT unit name",
    "3dT services",
    "3dT active hours",
    "AX billing customer",
    "ax_code",
    "AX vehicle",
    "product",
    "grp",
    "us_Status",
    "us_Last Data Elapsed",
    "days_silent",
    "probable_swap",
    "review2",
    "category",
    "distributor",
]
PROBABLE_SWAPS = ["k_3dT", "unit", "td_co", "k_AX", "veh_AX", "ax_cust_AX", "p_td"]
CUSTOMER_NAME_MAP = ["td_co", "ax_cust", "n"]
# A category users made sits beside the outcome (ADR 0016), so here every outcome is counted but the
# one that is in no figure. Device detail and the Devices screen still list those devices.
COUNTED = [o for o in Outcome if o is not LEFT_OUT]
BY_CATEGORY = ["category", *(o.value for o in COUNTED), "Total"]
BY_DISTRIBUTOR = ["distributor", *BY_CATEGORY[1:]]
NO_DISTRIBUTOR = "No distributor"
GAP_FLAGS = {"3dt_bills_more", "ax_bills_more", "same_count_different_units"}
Key = tuple[str, bool]


def _kept(devices: Iterable[DeviceResult], region: str) -> list[DeviceResult]:
    """The region's 3DT devices, and the devices that are on no invoice (they have no region)."""
    if region == "all":
        return list(devices)
    return [d for d in devices if d.td_region in (region, None)]


def _names(devices: Sequence[DeviceResult]) -> dict[Key, str]:
    """The display name of each customer: its AX name, else the key (a 3DT company)."""
    names: dict[Key, str] = {}
    for d in devices:
        key = (d.customer_id, d.customer_from_ax)
        if d.customer_from_ax and d.ax_billing_customer_name:
            names.setdefault(key, d.ax_billing_customer_name)
    return names


def _put(ws: Worksheet, rows: Iterable[Sequence[Any]]) -> None:
    for row in rows:
        ws.append(list(row))
        for cell in ws[ws.max_row]:
            if isinstance(cell.value, str) and cell.value.startswith("="):
                cell.data_type = "s"  # text, never a formula


def _finish(ws: Worksheet) -> None:
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for column in ws.columns:
        longest = max(len(str(c.value or "")) for c in column[:200])
        ws.column_dimensions[column[0].column_letter].width = min(45, max(10, longest + 2))


def build_list(title: str, headers: Sequence[str], rows: Iterable[Sequence[Any]]) -> Workbook:
    """One sheet with one list: the rows behind a team KPI."""
    book = Workbook()
    ws = book.worksheets[0]
    ws.title = title[:31]
    _put(ws, [headers, *rows])
    _finish(ws)
    return book


def _summary(
    devices: Sequence[DeviceResult], period: Period, region: str, silent: int
) -> list[Any]:
    td = [d for d in devices if d.counted]
    customers = roll_up(devices)
    rows: list[Any] = [
        ["Scope", region],
        ["Period", f"{period.year:04d}-{period.month:02d}"],
        ["3DT invoiced devices", len(td)],
        ["AX charged devices", sum(d.on_ax for d in devices)],
    ]
    on_td = Counter(d.outcome for d in td)
    for outcome in Outcome:
        if outcome is LEFT_OUT:
            left_out = sum(d.outcome is LEFT_OUT for d in devices)
            rows.append(
                [f"{outcome.value} (on the 3DT invoice, left out of every figure)", left_out]
            )
        elif outcome is Outcome.AX_ONLY:
            rows.append(
                [f"{outcome.value} (AX devices)", sum(d.outcome is outcome for d in devices)]
            )
        else:
            rows.append([f"{outcome.value} (3DT devices)", on_td[outcome]])
        if outcome is Outcome.OWN_CATEGORY:  # from Unexplained and from AX only
            on_ax = sum(d.outcome is outcome and not d.on_invoice for d in devices)
            rows.append([f"{outcome.value} (AX devices)", on_ax])
    rows += [
        ["Probable device swaps (devices)", sum(d.probable_swap for d in devices)],
        [
            f"Unexplained, silent over {silent} days",
            sum(
                d.outcome is Outcome.UNEXPLAINED
                and d.last_data_days is not None
                and d.last_data_days > silent
                for d in devices
            ),
        ],
        ["Customers OK", sum(c.flag == "ok" for c in customers)],
        ["Customers with a gap", sum(c.flag in GAP_FLAGS for c in customers)],
    ]
    return rows


def _by_region(devices: Sequence[DeviceResult]) -> list[Any]:
    counts: dict[str, Counter[str]] = {}
    for d in devices:
        counts.setdefault(d.td_region or NOT_ON_3DT, Counter())[d.outcome.value] += 1
    rows: list[Any] = []
    total: Counter[str] = Counter()
    for name in ("greece", "international", NOT_ON_3DT):
        if name in counts:
            rows.append([name, *(counts[name][o] for o in OUTCOMES), sum(counts[name].values())])
            total.update(counts[name])
    rows.append(["Total", *(total[o] for o in OUTCOMES), sum(total.values())])
    return rows


def _by_customer(devices: Sequence[DeviceResult], silent: int) -> list[Any]:
    names = _names(devices)
    groups: dict[Key, list[DeviceResult]] = {}
    for d in devices:
        groups.setdefault((d.customer_id, d.customer_from_ax), []).append(d)
    rows = []
    for c in roll_up(devices):
        key = (c.customer_id, c.from_ax)
        group = groups[key]
        o = c.outcomes
        rows.append(
            [
                names.get(key, c.customer_id),
                c.ax_devices,
                c.td_devices,
                o.get(Outcome.MATCHED_ID, 0),
                o.get(Outcome.UNEXPLAINED, 0),
                o.get(Outcome.ROUTES, 0),
                o.get(Outcome.TEMPLATE, 0),
                o.get(Outcome.STANDBY, 0),
                o.get(Outcome.ONCE, 0),
                o.get(Outcome.MATCHED_VEHICLE, 0),
                o.get(Outcome.AX_ONLY, 0),
                sum(d.probable_swap for d in group),
                ", ".join(sorted({d.td_region for d in group if d.td_region})),
                " | ".join(sorted({d.td_company for d in group if d.td_company}))[:200],
                None,
                sum(
                    d.outcome is Outcome.UNEXPLAINED
                    and d.last_data_days is not None
                    and d.last_data_days > silent
                    for d in group
                ),
                c.gap,
                c.flag,
                o.get(Outcome.OWN_CATEGORY, 0),
            ]
        )
    return sorted(rows, key=lambda r: (-r[4], -r[10], str(r[0])))


def _by_category(devices: Sequence[DeviceResult], names: Mapping[str, str]) -> list[Any]:
    counts: dict[str, Counter[Outcome]] = {}
    for d in devices:
        if d.category is not None:
            counts.setdefault(d.category, Counter())[d.outcome] += 1
    rows = [[names[k], *(n[o] for o in COUNTED), n.total()] for k, n in counts.items()]
    return sorted(rows, key=lambda r: str(r[0]))


def _by_distributor(devices: Sequence[DeviceResult], of: Mapping[str, str]) -> list[Any]:
    """Every device in the figures, so the rows add up to them; those without one come last."""
    counts: dict[str | None, Counter[Outcome]] = {}
    for d in devices:
        counts.setdefault(of.get(d.device_key), Counter())[d.outcome] += 1
    ordered = sorted(counts.items(), key=lambda c: (c[0] is None, c[0] or ""))
    return [[k or NO_DISTRIBUTOR, *(n[o] for o in COUNTED), n.total()] for k, n in ordered]


def _device_detail(
    devices: Sequence[DeviceResult], categories: Mapping[str, str], distributors: Mapping[str, str]
) -> list[Any]:
    names = _names(devices)
    rows = [
        [
            d.device_key,
            d.outcome.value,
            names.get((d.customer_id, d.customer_from_ax), d.customer_id),
            d.td_region or NOT_ON_3DT,
            d.td_invoice_no,
            d.td_company,
            d.td_unit_name,
            ", ".join(d.td_services),
            None,
            d.ax_billing_customer_name,
            d.ax_billing_customer_code,
            d.ax_vehicle,
            ", ".join(d.ax_products),
            None,
            d.unit_status,
            d.last_data_days,
            d.last_data_days,
            d.probable_swap,
            d.review_reason,
            None if d.category is None else categories[d.category],
            distributors.get(d.device_key),
        ]
        for d in devices
    ]
    return sorted(rows, key=lambda r: (r[1], str(r[2])))


def _probable_swaps(devices: Sequence[DeviceResult]) -> list[Any]:
    """Each flagged 3DT-only device with each flagged AX-only device on the same plate."""
    flagged = [d for d in devices if d.probable_swap]
    on_ax: dict[str, list[DeviceResult]] = {}
    for d in flagged:
        if d.on_ax and not d.on_invoice and (p := plate(d.ax_vehicle)):
            on_ax.setdefault(p, []).append(d)
    rows = []
    for d in flagged:
        if d.on_invoice and not d.on_ax and (p := plate(d.td_unit_name)):
            for other in on_ax.get(p, []):
                rows.append(
                    [
                        d.device_key,
                        d.td_unit_name,
                        d.td_company,
                        other.device_key,
                        other.ax_vehicle,
                        other.ax_billing_customer_name,
                        p,
                    ]
                )
    return sorted(rows, key=lambda r: (r[6], r[0], r[3]))


def _name_map(devices: Sequence[DeviceResult]) -> list[Any]:
    pairs = Counter(
        (d.td_company, d.ax_billing_customer_name)
        for d in devices
        if d.outcome is Outcome.MATCHED_ID
    )
    ordered = sorted(pairs.items(), key=lambda p: (-p[1], str(p[0][0]), str(p[0][1])))
    return [[company, customer, n] for (company, customer), n in ordered]


def build_workbook(
    devices: Iterable[DeviceResult],
    *,
    period: Period,
    region: str,
    silent_unit_days: int,
    category_names: Mapping[str, str],
    distributors: Mapping[str, str],
) -> Workbook:
    """region: greece, international or all. category_names: of the users' categories, by key.
    distributors: the name of each device's, by device key."""
    kept = _kept(devices, region)
    counted = [d for d in kept if d.outcome is not LEFT_OUT]
    sheets: list[tuple[str, list[str], list[Any]]] = [
        ("Summary", SUMMARY, _summary(kept, period, region, silent_unit_days)),
        ("By region", BY_REGION, _by_region(counted)),
        ("By customer", BY_CUSTOMER, _by_customer(counted, silent_unit_days)),
        ("Device detail", DEVICE_DETAIL, _device_detail(kept, category_names, distributors)),
        ("Probable swaps", PROBABLE_SWAPS, _probable_swaps(kept)),
        ("Customer name map", CUSTOMER_NAME_MAP, _name_map(kept)),
        ("By category", BY_CATEGORY, _by_category(counted, category_names)),
        ("By distributor", BY_DISTRIBUTOR, _by_distributor(counted, distributors)),
    ]
    book = Workbook()
    book.remove(book.active)
    for name, header, rows in sheets:
        ws = book.create_sheet(name)
        _put(ws, [header, *rows])
        _finish(ws)
    return book
