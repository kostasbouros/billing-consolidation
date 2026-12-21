"""Encryption of the TOTP secret at rest (authenticated: a changed ciphertext is refused)."""

import pytest
from cryptography.fernet import Fernet

from app.auth.secret_box import SecretBox, SecretBoxError

KEY = Fernet.generate_key().decode()


def test_a_secret_round_trips_and_the_ciphertext_hides_it() -> None:
    box = SecretBox(KEY)

    sealed = box.encrypt("JBSWY3DPEHPK3PXP")

    assert "JBSWY3DPEHPK3PXP" not in sealed
    assert box.decrypt(sealed) == "JBSWY3DPEHPK3PXP"


def test_encrypting_twice_gives_different_ciphertext() -> None:
    box = SecretBox(KEY)

    assert box.encrypt("same") != box.encrypt("same")


def test_another_key_cannot_read_it() -> None:
    sealed = SecretBox(KEY).encrypt("secret")

    with pytest.raises(SecretBoxError):
        SecretBox(Fernet.generate_key().decode()).decrypt(sealed)


def test_a_tampered_ciphertext_is_refused() -> None:
    box = SecretBox(KEY)
    sealed = box.encrypt("secret")
    tampered = sealed[:-4] + ("AAAA" if not sealed.endswith("AAAA") else "BBBB")

    with pytest.raises(SecretBoxError):
        box.decrypt(tampered)


@pytest.mark.parametrize("key", ["", "not-a-fernet-key", "short"])
def test_a_missing_or_malformed_key_is_refused_at_start(key: str) -> None:
    with pytest.raises(SecretBoxError):
        SecretBox(key)


def test_the_error_never_carries_the_key_or_the_secret() -> None:
    with pytest.raises(SecretBoxError) as caught:
        SecretBox("not-a-fernet-key")

    assert "not-a-fernet-key" not in str(caught.value)
