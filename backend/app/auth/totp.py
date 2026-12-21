"""Time-based one-time passwords (RFC 6238 with RFC 4226 truncation): HMAC-SHA1, 30 s steps,
6 digits, the combination every authenticator app supports. Standard library only."""

import base64
import hashlib
import hmac
import secrets
import struct
from urllib.parse import quote

STEP_SECONDS = 30
DIGITS = 6
SKEW_STEPS = 1  # one step either side, for clocks that differ a little


def generate_secret() -> str:
    """160 random bits, base32 without padding, as authenticator apps expect."""
    return base64.b32encode(secrets.token_bytes(20)).decode()


def _hotp(secret_b32: str, counter: int, digits: int) -> str:
    key = base64.b32decode(secret_b32, casefold=True)
    mac = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    value = struct.unpack(">I", mac[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10**digits).zfill(digits)


def code_at(secret_b32: str, timestamp: int, digits: int = DIGITS) -> str:
    return _hotp(secret_b32, timestamp // STEP_SECONDS, digits)


def verify(secret_b32: str, code: str, now: int) -> int | None:
    """The time step the code belongs to, or None. Callers keep the last accepted step and
    refuse any step at or below it, so a code cannot be used twice."""
    cleaned = "".join(code.split())
    if len(cleaned) != DIGITS or not (cleaned.isascii() and cleaned.isdigit()):
        return None
    current = now // STEP_SECONDS
    accepted: int | None = None
    for step in range(current - SKEW_STEPS, current + SKEW_STEPS + 1):
        # Every candidate is compared, so timing does not reveal which step matched.
        if hmac.compare_digest(_hotp(secret_b32, step, DIGITS), cleaned):
            accepted = step
    return accepted


def provisioning_uri(secret_b32: str, account: str, issuer: str) -> str:
    label = f"{quote(issuer, safe='')}:{quote(account, safe='')}"
    return (
        f"otpauth://totp/{label}?secret={secret_b32}&issuer={quote(issuer, safe='')}"
        f"&algorithm=SHA1&digits={DIGITS}&period={STEP_SECONDS}"
    )
