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


def test_vehicle_key_keeps_greek_letters_that_have_no_latin_look_alike() -> None:
    assert vehicle_key("ΓΔΛ 12") == "ΓΔΛ12"
