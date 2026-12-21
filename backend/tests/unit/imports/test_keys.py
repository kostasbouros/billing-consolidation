from datetime import datetime

from app.imports.keys import device_key, key_text, vehicle_key


def test_device_key_trims_upper_cases_and_removes_all_whitespace() -> None:
    assert device_key(" 3568 1234 ") == "35681234"
    assert device_key("ab\tc\u00a0d\n") == "ABCD"


def test_key_text_keeps_strings_with_leading_zeros() -> None:
    assert key_text("012345") == ("012345", None)


def test_key_text_turns_an_integer_into_its_digits() -> None:
    assert key_text(356812345678901) == ("356812345678901", None)


def test_key_text_reports_blank_as_none_without_an_issue() -> None:
    assert key_text(None) == (None, None)
    assert key_text("   ") == (None, None)


def test_key_text_refuses_a_float_instead_of_guessing() -> None:
    assert key_text(3.56812345678901e14) == (None, "key_scientific_notation")
    assert key_text(12.5) == (None, "key_fractional")


def test_key_text_refuses_text_in_excels_scientific_notation() -> None:
    # Excel's General format: one digit, an optional decimal part, E, then a sign.
    for text in ("3.56938E+14", "3,56938E+14", "4E+14", " 8.9E-05 ", "3.56938e+14"):
        assert key_text(text) == (None, "key_scientific_notation"), text


def test_key_text_keeps_ids_that_only_look_like_an_exponent() -> None:
    # Real device IDs can be digits, E, digits; Excel never writes those without a sign.
    for text in ("860E1234", "35E12", "1E5", "123456E+7", "12.5E+3"):
        assert key_text(text) == (text, None), text


def test_key_text_refuses_other_types() -> None:
    assert key_text(True) == (None, "key_unexpected_type")
    assert key_text(datetime(2026, 1, 1)) == (None, "key_unexpected_type")


def test_vehicle_key_maps_greek_look_alikes_and_strips_symbols() -> None:
    assert vehicle_key("ΙΚΑ-1234") == "IKA1234"
    assert vehicle_key("ika 1234") == "IKA1234"
    assert vehicle_key("ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ") == "ABEZHIKMNOPTYX"


def test_vehicle_key_needs_five_characters() -> None:
    assert vehicle_key("AB-12") is None
    assert vehicle_key("ABC12") == "ABC12"


def test_vehicle_key_writes_greek_letters_without_a_look_alike_in_latin() -> None:
    # Owner, 20 Dec 2026: every Greek letter is treated as Latin (was: kept as Greek).
    assert vehicle_key("ΓΔΛ 12") == "GDL12"


def test_vehicle_key_removes_greek_accents() -> None:
    assert vehicle_key("BNY-9918 Όόχμζ") == "BNY9918OOXMZ"
    assert vehicle_key("ΆΈΉΊΌΎΏ ϊΰ") == "AEHIOYWIY"


def test_vehicle_key_transliterates_greek_letters_without_a_latin_look_alike() -> None:
    assert vehicle_key("ΓΔΘΛΞΠΣΦΨΩ") == "GDQLJPSFYW"
    assert vehicle_key("γδθλξπσςφψω") == "GDQLJPSSFYW"


def test_vehicle_key_leaves_only_latin_letters_and_digits() -> None:
    key = vehicle_key("Φορτηγό ΠΚΜ-1234 (Ψυγείο)")
    assert key is not None
    assert key.isascii()
