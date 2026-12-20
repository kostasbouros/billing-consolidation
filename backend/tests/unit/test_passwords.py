from app.auth.passwords import hash_password, verify_password


def test_hash_is_argon2id_and_not_the_password() -> None:
    hashed = hash_password("correct horse battery")

    assert hashed.startswith("$argon2id$")
    assert "correct horse battery" not in hashed


def test_verify_accepts_right_and_rejects_wrong_password() -> None:
    hashed = hash_password("s3cret-pass")

    assert verify_password(hashed, "s3cret-pass") is True
    assert verify_password(hashed, "s3cret-pasS") is False


def test_verify_rejects_a_malformed_hash_instead_of_raising() -> None:
    assert verify_password("not-a-hash", "anything") is False
