"""ADR 0001: no euro fields before Phase 9. A column whose name has one of these words
(split on '_') is refused; recon_run.totals holds counts, and 'totals' is not 'total'."""

from app.db.models import Base

EURO_WORDS = {"cost", "price", "discount", "total", "euro", "amount", "τιμή", "σύνολο"}


def test_no_table_has_a_euro_column() -> None:
    found = [
        f"{table.fullname}.{column.name}"
        for table in Base.metadata.tables.values()
        for column in table.columns
        if EURO_WORDS & set(column.name.lower().split("_"))
    ]
    assert found == []


def test_the_check_would_catch_a_cost_column() -> None:
    assert EURO_WORDS & set("td_cost".split("_"))
    assert EURO_WORDS & set("line_total".split("_"))
