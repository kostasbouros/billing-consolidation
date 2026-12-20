"""Period checks at import (plan 5, step 2). The upload chooses the period."""

import re
from datetime import date, timedelta

from app.imports.errors import ImportFileError, Issue
from app.recon.period import Period

AX_FILE_DATE = re.compile(r"(\d{1,2})-(\d{1,2})-(\d{4})")
AX_FILE_DATE_LIMIT = timedelta(days=45)


def check_invoice_period(invoice_period: str, *, upload_period: str, file_name: str) -> None:
    if invoice_period != upload_period:
        raise ImportFileError(
            f"{file_name}: the invoice is for {invoice_period}, the upload for {upload_period}",
            code="period_mismatch",
        )


def ax_file_date_issues(file_name: str, *, period: str) -> list[Issue]:
    """The AX period is always the upload's; a late date in the file name only warns."""
    match = AX_FILE_DATE.search(file_name)
    if match is None:
        return []
    try:
        dated = date(int(match[3]), int(match[2]), int(match[1]))
    except ValueError:
        return []
    if dated - Period.parse(period).end <= AX_FILE_DATE_LIMIT:
        return []
    return [
        Issue(
            "ax_file_date_late",
            "warning",
            f"{file_name}: dated {dated.isoformat()}, more than 45 days after {period} ended; "
            "check the period",
        )
    ]
