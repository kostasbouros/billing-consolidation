"""TOTP (RFC 6238, HMAC-SHA1, 30 s step). The vectors are RFC 6238 Appendix B, written by hand:
the shared secret is the ASCII string 12345678901234567890, here in base32."""

import base64

import pytest

from app.auth import totp

RFC_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # noqa: S105 - the RFC 6238 test secret, base32

# (unix time, 8-digit code) from RFC 6238 Appendix B, SHA-1.
RFC_8_DIGIT = [
    (59, "94287082"),
    (1111111109, "07081804"),
    (1111111111, "14050471"),
    (1234567890, "89005924"),
    (2000000000, "69279037"),
    (20000000000, "65353130"),
]


def test_the_rfc_secret_is_the_rfc_ascii_string() -> None:
    assert base64.b32decode(RFC_SECRET) == b"12345678901234567890"


@pytest.mark.parametrize(("when", "expected"), RFC_8_DIGIT)
def test_eight_digit_codes_match_the_rfc_vectors(when: int, expected: str) -> None:
    assert totp.code_at(RFC_SECRET, when, digits=8) == expected


@pytest.mark.parametrize(("when", "expected"), RFC_8_DIGIT)
def test_six_digit_codes_are_the_last_six_of_the_rfc_vectors(when: int, expected: str) -> None:
    # Same 31-bit number, reduced modulo 10**6 instead of 10**8.
    assert totp.code_at(RFC_SECRET, when) == expected[-6:]


def test_a_code_holds_for_the_whole_thirty_second_step() -> None:
    assert totp.code_at(RFC_SECRET, 60) == totp.code_at(RFC_SECRET, 89)
    assert totp.code_at(RFC_SECRET, 89) != totp.code_at(RFC_SECRET, 90)


def test_verify_returns_the_step_of_the_code_it_accepted() -> None:
    now = 1111111111  # step 37037037
    code = totp.code_at(RFC_SECRET, now)

    assert totp.verify(RFC_SECRET, code, now) == 37037037


def test_verify_allows_one_step_of_clock_skew_either_way() -> None:
    now = 1111111111
    earlier = totp.code_at(RFC_SECRET, now - 30)
    later = totp.code_at(RFC_SECRET, now + 30)

    assert totp.verify(RFC_SECRET, earlier, now) == 37037036
    assert totp.verify(RFC_SECRET, later, now) == 37037038


def test_verify_refuses_two_steps_away() -> None:
    now = 1111111111

    assert totp.verify(RFC_SECRET, totp.code_at(RFC_SECRET, now - 60), now) is None
    assert totp.verify(RFC_SECRET, totp.code_at(RFC_SECRET, now + 60), now) is None


@pytest.mark.parametrize("bad", ["", "12345", "1234567", "abcdef", "12 34", "１２３４５６"])
def test_verify_refuses_anything_that_is_not_six_digits(bad: str) -> None:
    assert totp.verify(RFC_SECRET, bad, 1111111111) is None


def test_verify_ignores_spaces_around_and_inside_a_pasted_code() -> None:
    now = 1111111111
    code = totp.code_at(RFC_SECRET, now)

    assert totp.verify(RFC_SECRET, f" {code[:3]} {code[3:]} ", now) == 37037037


def test_a_new_secret_is_160_random_bits_in_base32() -> None:
    first, second = totp.generate_secret(), totp.generate_secret()

    assert first != second
    assert len(first) == 32 and first == first.upper() and "=" not in first
    assert len(base64.b32decode(first)) == 20


def test_the_provisioning_uri_is_what_authenticator_apps_read() -> None:
    uri = totp.provisioning_uri(RFC_SECRET, "user@example.test", "Billing Consolidation Portal")

    assert uri == (
        "otpauth://totp/Billing%20Consolidation%20Portal:user%40example.test"
        f"?secret={RFC_SECRET}&issuer=Billing%20Consolidation%20Portal"
        "&algorithm=SHA1&digits=6&period=30"
    )
