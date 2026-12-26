"""Which distributor a device gets (ADR 0017). Expected values are worked out by hand.

KENYA and PNG stand for the ids of two distributors.
"""

from app.imports.invoice import InvoiceFile
from app.imports.units import UnitListing
from app.recon.distributors import device_distributors
from app.recon.engine import reconcile
from tests.unit.recon.rows import NOV, ax, ax_file, inv, invoice_file, listing, rules, unit

KENYA, PNG = 1, 2


def _given(
    *files: tuple[InvoiceFile, int | None],
    lines: tuple[object, ...] = (),
    units: UnitListing | None = None,
    listed: dict[str, int | None] | None = None,
) -> dict[str, int]:
    units = units or listing()
    result = reconcile(
        invoices=[f for f, _ in files],
        ax=ax_file(*lines),  # type: ignore[arg-type]
        units=units,
        rules=rules(),
        period=NOV,
    )
    return device_distributors(result, files, units, listed or {})


def test_a_device_takes_the_distributor_of_its_invoice_file() -> None:
    kenya, png = invoice_file(inv("K1"), inv("k 2")), invoice_file(inv("P1", "DIGITEC"))
    assert _given((kenya, KENYA), (png, PNG)) == {"K1": KENYA, "K2": KENYA, "P1": PNG}


def test_without_any_distributor_no_device_gets_one() -> None:
    assert _given((invoice_file(inv("K1")), None), lines=(ax("K1"), ax("K2"))) == {}


def test_a_device_on_two_invoices_takes_the_one_its_invoice_number_comes_from() -> None:
    first = invoice_file(inv("D1", invoice="100"))
    second = invoice_file(inv("D1", invoice="200"))
    assert _given((first, KENYA), (second, PNG)) == {"D1": KENYA}


def test_the_file_with_a_disregarded_line_of_the_device_does_not_decide() -> None:
    first = invoice_file(inv("D1", "G4S", invoice="100"))
    second = invoice_file(inv("D1", invoice="200"))
    assert _given((first, KENYA), (second, PNG)) == {"D1": PNG}


def test_the_invoice_file_wins_over_the_unit_listing() -> None:
    assert _given(
        (invoice_file(inv("D1")), KENYA), units=listing(unit("D1")), listed={"D1": PNG}
    ) == {"D1": KENYA}


def test_a_device_on_no_invoice_takes_the_distributor_of_its_unit_listing() -> None:
    found = _given(
        (invoice_file(inv("K1")), KENYA),
        lines=(ax("P1", customer="C9"),),
        units=listing(unit("P1", company="DIGITEC"), unit("P2", company="DIGITEC")),
        listed={"P1": PNG, "P2": PNG},
    )
    assert found == {"K1": KENYA, "P1": PNG, "P2": PNG}  # P2 is an Active unit on neither side


def test_a_listing_of_many_distributors_gives_a_unit_its_companys() -> None:
    found = _given(
        (invoice_file(inv("P1", "Digitec")), PNG),
        units=listing(unit("P2", company=" DIGITEC "), unit("X1", company="OTHER")),
    )
    assert found == {"P1": PNG, "P2": PNG}


def test_a_company_under_two_distributors_passes_on_neither() -> None:
    found = _given(
        (invoice_file(inv("K1", "SHELL")), KENYA),
        (invoice_file(inv("P1", "SHELL")), PNG),
        units=listing(unit("U1", company="SHELL")),
    )
    assert found == {"K1": KENYA, "P1": PNG}


def test_a_company_partly_on_a_file_without_a_distributor_passes_on_none() -> None:
    found = _given(
        (invoice_file(inv("K1", "SHELL")), KENYA),
        (invoice_file(inv("N1", "SHELL")), None),
        units=listing(unit("U1", company="SHELL")),
    )
    assert found == {"K1": KENYA}


def test_an_ax_only_device_takes_the_distributor_of_its_ax_customer() -> None:
    found = _given(
        (invoice_file(inv("K1")), KENYA),
        lines=(ax("K1", customer="C1"), ax("A1", customer="C1"), ax("A2", customer="C2")),
    )
    assert found == {"K1": KENYA, "A1": KENYA}


def test_an_ax_customer_with_two_distributors_passes_on_neither() -> None:
    found = _given(
        (invoice_file(inv("K1", "ONE")), KENYA),
        (invoice_file(inv("P1", "TWO")), PNG),
        lines=(ax("K1", customer="C1"), ax("P1", customer="C1"), ax("A1", customer="C1")),
    )
    assert found == {"K1": KENYA, "P1": PNG}
