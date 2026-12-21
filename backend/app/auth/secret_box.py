"""Encryption of secrets at rest (the TOTP secret) with Fernet: AES-128-CBC plus an HMAC, so a
changed ciphertext is refused. The key comes from the environment, never from code or the
database. Errors never carry the key or the secret."""

from cryptography.fernet import Fernet, InvalidToken


class SecretBoxError(Exception):
    pass


class SecretBox:
    def __init__(self, key: str) -> None:
        try:
            self._fernet = Fernet(key.encode())
        except (ValueError, TypeError):
            raise SecretBoxError("The encryption key is missing or malformed") from None

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode()).decode()

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode()).decode()
        except InvalidToken:
            raise SecretBoxError("The stored secret cannot be decrypted with this key") from None
