"""Which distributor each device of a run belongs to (ADR 0017).

A person says which distributor a 3DTracking file is of; the AX file holds every distributor's
devices and has none. Kept apart from the engine, because it changes no match and no figure.
Pure: distributors are ids, and what is ambiguous gets none.
"""

from collections.abc import Hashable, Iterable, Mapping, Sequence

from app.imports.invoice import InvoiceFile
from app.imports.keys import device_key
from app.imports.units import UnitListing
from app.recon.engine import Reconciliation, company_key


def _agreed[K: Hashable](pairs: Iterable[tuple[K, int | None]]) -> dict[K, int]:
    """key -> its distributor, for the keys whose every pair names the same one."""
    seen: dict[K, set[int | None]] = {}
    for key, distributor in pairs:
        seen.setdefault(key, set()).add(distributor)
    return {k: d for k, (d, *more) in seen.items() if d is not None and not more}


def device_distributors(
    result: Reconciliation,
    invoices: Sequence[tuple[InvoiceFile, int | None]],
    units: UnitListing,
    listed: Mapping[str, int | None],
) -> dict[str, int]:
    """Device key -> distributor, for the run's devices and its Active units on neither side.

    The first that applies: the invoice file the device's invoice number comes from; its unit
    listing file (`listed`, by device key); its 3DT company, if every invoiced device of it is of
    one distributor; its AX customer, if all of its devices that have a distributor share it."""
    by_line: dict[tuple[str, str | None], int | None] = {}
    for file, distributor in invoices:
        for line in file.lines:
            if line.imei and (key := device_key(line.imei)):
                by_line.setdefault((key, line.invoice), distributor)
    invoiced = {
        d.device_key: by_line.get((d.device_key, d.td_invoice_no))
        for d in result.devices
        if d.on_invoice
    }

    company: dict[str, str | None] = {}
    for unit in units.units:
        if unit.identifier and (key := device_key(unit.identifier)):
            company.setdefault(key, unit.company)  # the first row wins, as in the engine
    company |= {d.device_key: d.td_company for d in result.devices if d.on_invoice}
    of_company = _agreed(
        (company_key(name), distributor)
        for key, distributor in invoiced.items()
        if (name := company[key])
    )

    found: dict[str, int] = {}
    for key in [
        *(d.device_key for d in result.devices),
        *(a.device_key for a in result.active_units),
    ]:
        distributor = invoiced.get(key) or listed.get(key)
        if distributor is None and (name := company.get(key)):
            distributor = of_company.get(company_key(name))
        if distributor is not None:
            found[key] = distributor

    of_customer = _agreed(
        (d.customer_id, found[d.device_key])
        for d in result.devices
        if d.customer_from_ax and d.device_key in found
    )
    for d in result.devices:
        if d.customer_from_ax and d.customer_id in of_customer:
            found.setdefault(d.device_key, of_customer[d.customer_id])
    return found
