"""Key columns (IMEI, SERIAL, SIM, Identifier) are always text, never numbers."""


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
VEHICLE_KEY_MIN = 5


def vehicle_key(text: str) -> str | None:
    """Upper-case, map Greek look-alikes to Latin, keep letters and digits; None if under 5."""
    key = "".join(ch for ch in text.upper().translate(GREEK_TO_LATIN) if ch.isalnum())
    return key if len(key) >= VEHICLE_KEY_MIN else None
