"""Plan 5 step 2: an invoice's period must be the upload period; an AX file whose name is
dated more than 45 days after the period end only raises a warning."""

import pytest

from app.imports.errors import ImportFileError
from app.imports.period_checks import ax_file_date_issues, check_invoice_period

AX_NAME = "12.Συμφωνίες 14-12-2026.xlsx"


def test_an_invoice_for_the_upload_period_passes() -> None:
    check_invoice_period("2026-11", upload_period="2026-11", file_name="inv.xlsx")


def test_an_invoice_for_another_period_is_refused() -> None:
    with pytest.raises(ImportFileError, match="2026-11.*2026-10") as caught:
        check_invoice_period("2026-11", upload_period="2026-10", file_name="inv.xlsx")
    assert caught.value.code == "period_mismatch"


def test_the_november_ax_export_dated_in_december_gives_no_warning() -> None:
    assert ax_file_date_issues(AX_NAME, period="2026-11") == []


def test_an_ax_file_dated_long_after_the_period_gives_a_warning() -> None:
    (issue,) = ax_file_date_issues(AX_NAME, period="2026-09")
    assert (issue.code, issue.severity) == ("ax_file_date_late", "warning")


@pytest.mark.parametrize(
    ("name", "warned"),
    [
        ("ax 14-01-2027.xlsx", False),  # 30 Nov + 45 days = 14 Jan: on the limit
        ("ax 15-01-2027.xlsx", True),  # one day past it
        ("ax.xlsx", False),  # no date in the name
        ("ax 31-02-2027.xlsx", False),  # not a real date
    ],
)
def test_the_45_day_limit(name: str, warned: bool) -> None:
    assert bool(ax_file_date_issues(name, period="2026-11")) is warned
