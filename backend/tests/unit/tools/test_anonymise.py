"""The anonymiser runs on synthetic workbooks here; the owner runs it on data/."""

from datetime import date
from pathlib import Path

import pytest
from openpyxl import load_workbook

from app.imports.ax import AxFile
from app.imports.invoice import InvoiceFile
from app.imports.keys import vehicle_key
from app.imports.parse import parse_file
from app.imports.units import UnitListing
from tests.unit.imports.test_ax import ax_row
from tests.unit.imports.test_invoice import line
from tests.unit.imports.test_units import unit_row
from tests.unit.imports.xlsx import (
    AX_HEADER,
    INVOICE_HEADER,
    UNIT_HEADER,
    UNIT_PREAMBLE,
    write_xlsx,
)
from tools.anonymise import Report, anonymise, main

SECRET = b"test-secret-not-real-0123456789"
IMEI_1 = 356000000000001
PERSON = "Παπαδόπουλος Γιώργος"
REAL_VALUES = [
    "356000000000001",
    "356000000000002",
    "356000000000004",
    "6970000001",
    "1234",
    "4321",
    "g@x.gr",
    PERSON,
    "Γιώργος",
    "Acme Transport",
    "SER-77",
]


def inv_line(imei: object, company: str, unit: str) -> list[object]:
    row = line(imei, company=company)
    row[1] = unit
    return row


@pytest.fixture
def sources(tmp_path: Path) -> tuple[Path, Path, Path]:
    src = tmp_path / "src"
    src.mkdir()
    invoice = write_xlsx(
        src / "inv.xlsx",
        {
            "November 2026": [
                INVOICE_HEADER,
                inv_line(IMEI_1, "Acme Transport", "ΙΚΑ-1234 (Γιώργος)"),
                inv_line(356000000000002, "G4S", "XYZ9876"),
                inv_line(356000000000003, "Route Partner SA", "ABC 5555"),
                inv_line(None, "Acme Transport", "BLANK 1"),
            ]
        },
    )
    customer = {
        "billing_customer_name": PERSON,
        "billing_customer_code": "C100",
        "customer_code": "C100",
        "vehicle_plate": "ΙΚΑ 1234",
        "sim": "6970000001",
    }
    ended = {"vehicle_plate": "ΜΝΟ 4321", "service_end": date(2026, 6, 30)}
    ax = write_xlsx(
        src / "ax.xlsx",
        {
            "41": [AX_HEADER, ax_row("AG-1", 1, str(IMEI_1), **customer)],
            "49": [
                AX_HEADER,
                ax_row("AG-1", 1, str(IMEI_1), **customer),
                ax_row("AG-2", 1, "SER-77", **ended),
            ],
        },
    )
    units = write_xlsx(
        src / "units.xlsx",
        {
            "Sheet1": [
                *UNIT_PREAMBLE,
                UNIT_HEADER,
                unit_row(IMEI_1, company="Acme Transport", unit_sim="6970000001"),
                unit_row(356000000000004, status="Inactive"),
                unit_row(356000000000004, status="Inactive"),
            ]
        },
    )
    return invoice, ax, units


def run(sources: tuple[Path, Path, Path], out: Path, secret: bytes = SECRET) -> Report:
    invoice, ax, units = sources
    return anonymise(
        invoice, ax, units, out, secret=secret, seed=7, size=200, rule_patterns=["ROUTE"]
    )


def cells(path: Path) -> list[object]:
    wb = load_workbook(path)
    return [c for ws in wb for row in ws.iter_rows(values_only=True) for c in row]


def outputs(out: Path) -> tuple[InvoiceFile, AxFile, UnitListing]:
    inv, ax, units = (
        parse_file(out / "invoice_3dt.xlsx"),
        parse_file(out / "ax.xlsx"),
        parse_file(out / "unit_listing.xlsx"),
    )
    assert isinstance(inv, InvoiceFile)
    assert isinstance(ax, AxFile)
    assert isinstance(units, UnitListing)
    return inv, ax, units


def test_outputs_parse_and_keep_every_row_of_a_small_input(
    sources: tuple[Path, Path, Path], tmp_path: Path
) -> None:
    run(sources, tmp_path / "out")
    inv, ax, units = outputs(tmp_path / "out")

    assert inv.period == "2026-11"
    assert len(inv.lines) == 4
    assert len(ax.lines) == 2
    assert [i.code for i in ax.issues] == ["ax_duplicate_line"]
    assert len(units.units) == 3


def test_no_real_identifier_name_or_email_survives(
    sources: tuple[Path, Path, Path], tmp_path: Path
) -> None:
    run(sources, tmp_path / "out")

    text = " ".join(
        str(c) for f in (tmp_path / "out").glob("*.xlsx") for c in cells(f) if c is not None
    )
    for real in REAL_VALUES:
        assert real not in text, real


def test_the_same_device_and_sim_map_to_the_same_fake_in_every_file(
    sources: tuple[Path, Path, Path], tmp_path: Path
) -> None:
    run(sources, tmp_path / "out")
    inv, ax, units = outputs(tmp_path / "out")

    fake = inv.lines[0].imei
    assert fake is not None and fake != str(IMEI_1) and len(fake) == 15
    assert ax.lines[0].serial == fake
    assert units.units[0].identifier == fake
    assert ax.lines[0].sim == units.units[0].unit_sim
    assert ax.lines[0].customer_code == ax.lines[0].billing_customer_code


def test_rule_and_disregarded_companies_keep_their_names(
    sources: tuple[Path, Path, Path], tmp_path: Path
) -> None:
    report = run(sources, tmp_path / "out")
    inv, _, units = outputs(tmp_path / "out")

    companies = [x.company for x in inv.lines]
    assert companies[1] == "G4S"
    assert companies[2] == "Route Partner SA"
    assert companies[0] != "Acme Transport"
    assert companies[0] == units.units[0].company
    assert report.kept_names == ["G4S", "Route Partner SA"]


def test_plates_stay_matchable_and_keep_their_script(
    sources: tuple[Path, Path, Path], tmp_path: Path
) -> None:
    run(sources, tmp_path / "out")
    inv, ax, _ = outputs(tmp_path / "out")

    unit_name = inv.lines[0].unit_name
    plate = ax.lines[0].vehicle_plate
    assert unit_name is not None and plate is not None
    outside = unit_name.split("(")[0]
    assert vehicle_key(outside) == vehicle_key(plate)
    assert all("Α" <= ch <= "Ω" for ch in plate if ch.isalpha())
    assert plate[3] == " " and unit_name[3] == "-" and "(" in unit_name


def test_same_secret_and_seed_give_identical_output(
    sources: tuple[Path, Path, Path], tmp_path: Path
) -> None:
    run(sources, tmp_path / "a")
    run(sources, tmp_path / "b")

    for name in ("invoice_3dt.xlsx", "ax.xlsx", "unit_listing.xlsx"):
        assert cells(tmp_path / "a" / name) == cells(tmp_path / "b" / name)


def test_another_secret_gives_other_fakes(sources: tuple[Path, Path, Path], tmp_path: Path) -> None:
    run(sources, tmp_path / "a")
    run(sources, tmp_path / "b", secret=b"another-secret-0123456789abcdef")

    assert outputs(tmp_path / "a")[0].lines[0].imei != outputs(tmp_path / "b")[0].lines[0].imei


def test_report_counts_each_stratum(sources: tuple[Path, Path, Path], tmp_path: Path) -> None:
    report = run(sources, tmp_path / "out")

    assert report.strata["matched"] == (1, 1)
    assert report.strata["3dt_only"] == (2, 2)
    assert report.strata["ax_only"] == (1, 1)
    assert report.strata["ended_line"] == (1, 1)
    assert report.strata["g4s"] == (1, 1)
    assert report.strata["duplicate_identifier"] == (1, 1)
    assert report.strata["duplicate_ax_key"] == (1, 1)
    assert report.strata["both_ax_sheets"] == (1, 1)


def test_sample_size_caps_the_devices(sources: tuple[Path, Path, Path], tmp_path: Path) -> None:
    invoice, ax, units = sources
    report = anonymise(
        invoice, ax, units, tmp_path / "out", secret=SECRET, seed=7, size=2, per_stratum=1
    )

    assert report.devices <= 2 + len(report.strata)


def test_cli_refuses_to_run_without_a_long_secret(
    sources: tuple[Path, Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    invoice, ax, units = sources
    monkeypatch.setenv("ANONYMISE_SECRET", "short")
    args = ["--invoice", str(invoice), "--ax", str(ax), "--units", str(units)]

    with pytest.raises(SystemExit, match="ANONYMISE_SECRET"):
        main([*args, "--out", str(tmp_path / "out")])
