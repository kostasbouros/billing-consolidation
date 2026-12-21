"""Key columns (IMEI, SERIAL, SIM, Identifier) are always text, never numbers."""

import re
import unicodedata

# What Excel writes for a long number it saved to CSV: 3.56938E+14. The digits are lost.
# Its General format has one digit, an optional decimal part, E and a sign. IDs such as
# 860E1234 have no sign and stay text.
SCIENTIFIC = re.compile(r"^[+-]?\d(?:[.,]\d+)?[eE][+-]\d+$")


def device_key(text: str) -> str:
    """Trim, upper-case and remove all whitespace. Match on this before anything else."""
    return "".join(text.split()).upper()


def key_text(value: object) -> tuple[str | None, str | None]:
    """Return (text, issue_code) for a key cell; a blank cell gives (None, None).

    Excel may store a 15-digit IMEI as a number. An integer is turned back into its digits.
    A float means precision may already be lost, so it is refused, never guessed.
    """
    if value is None:
        return None, None
    if isinstance(value, str):
        text = value.strip()
        if SCIENTIFIC.match(text):
            return None, "key_scientific_notation"
        return (text or None), None
    if isinstance(value, bool):
        return None, "key_unexpected_type"
    if isinstance(value, int):
        return str(value), None
    if isinstance(value, float):
        return None, "key_scientific_notation" if value.is_integer() else "key_fractional"
    return None, "key_unexpected_type"


# Greek capitals that look like Latin ones, as on number plates.
GREEK_TO_LATIN = str.maketrans("ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ", "ABEZHIKMNOPTYX")
# Owner, 20 Dec 2026: treat every Greek letter as Latin. The rest map one letter each.
GREEK_OTHERS_TO_LATIN = str.maketrans("ΓΔΘΛΞΠΣΦΨΩ", "GDQLJPSFYW")
VEHICLE_KEY_MIN = 5


def latin(text: str) -> str:
    """Upper-case, remove accents and write every Greek letter as a Latin one."""
    bare = "".join(
        ch for ch in unicodedata.normalize("NFD", text.upper()) if not unicodedata.combining(ch)
    )
    return bare.translate(GREEK_TO_LATIN).translate(GREEK_OTHERS_TO_LATIN)


def vehicle_key(text: str) -> str | None:
    """Latin letters and digits of the name (see latin()); None if under 5 characters."""
    key = "".join(ch for ch in latin(text) if ch.isascii() and ch.isalnum())
    return key if len(key) >= VEHICLE_KEY_MIN else None
