"""dash_history.csv (monthly_recon.py's trend file): its columns, months and counts are checked
before anything is loaded. The header below is the row monthly_recon.py writes each month."""

from datetime import date

import pytest

from app.db.load_history import HistoryFileError, parse_history

HEADER = (
    "month,td_units,ax_units,matched,td_only,ax_only,routes,templates,standby,once,name_matched,"
    "probable_swaps,td_only_name_match,ax_only_name_match,td_only_silent_90d,"
    "ax_vehicles_without_serial,customers_ok,customers_gap,customers_routes"
)
OCT = "2026-10,300,250,200,40,10,5,4,3,2,6,7,1,1,8,9,60,30,2"
SEP = "2026-09,290,240,190,41,11,5,4,3,2,6,7,1,1,8,9,61,31,2"


def test_a_valid_file_gives_one_row_per_month() -> None:
    rows = parse_history("\ufeff" + "\n".join([HEADER, OCT, SEP]) + "\n")
    assert [r.period for r in rows] == [date(2026, 10, 1), date(2026, 9, 1)]
    assert rows[0].values == {
        "td_units": 300,
        "ax_units": 250,
        "matched": 200,
        "td_only": 40,
        "ax_only": 10,
        "routes": 5,
        "templates": 4,
        "standby": 3,
        "once": 2,
        "name_matched": 6,
        "probable_swaps": 7,
        "td_only_name_match": 1,
        "ax_only_name_match": 1,
        "td_only_silent_90d": 8,
        "ax_vehicles_without_serial": 9,
        "customers_ok": 60,
        "customers_gap": 30,
        "customers_routes": 2,
    }


def test_column_order_does_not_matter_and_a_blank_count_is_none() -> None:
    columns = HEADER.split(",")
    values = OCT.split(",")
    values[columns.index("td_units")] = ""
    swapped = [columns[-1], *columns[:-1]]
    swapped_values = [values[-1], *values[:-1]]
    (row,) = parse_history(",".join(swapped) + "\n" + ",".join(swapped_values) + "\n")
    assert row.period == date(2026, 10, 1)
    assert row.values["td_units"] is None
    assert row.values["customers_routes"] == 2


@pytest.mark.parametrize(
    ("text", "needle"),
    [
        (HEADER.replace(",customers_gap", "") + "\n", "missing: customers_gap"),
        (HEADER + ",surprise\n", "unknown: surprise"),
        ("\n".join([HEADER, OCT.replace("2026-10", "2026-13")]), "line 2"),
        ("\n".join([HEADER, OCT.replace("2026-10", "Oct 2026")]), "line 2"),
        ("\n".join([HEADER, OCT.replace(",300,", ",30.5,")]), "td_units"),
        ("\n".join([HEADER, OCT.replace(",300,", ",-1,")]), "td_units"),
        ("\n".join([HEADER, OCT, OCT]), "2026-10 twice"),
        ("\n".join([HEADER, OCT + ",5"]), "line 2"),
        ("", "empty"),
    ],
)
def test_a_bad_file_is_refused_with_a_message(text: str, needle: str) -> None:
    with pytest.raises(HistoryFileError, match=needle):
        parse_history(text)
