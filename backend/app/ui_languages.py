"""The languages the portal's screens can be translated into, and the placeholder check. Pure.

Greek and English are built into the web app; the others live in core.ui_text. All are written
left to right: the screens have no right-to-left layout.
"""

import re

BUILT_IN = ("el", "en")
LANGUAGES: dict[str, str] = {
    "el": "Greek",
    "en": "English",
    "sq": "Albanian",
    "bg": "Bulgarian",
    "hr": "Croatian",
    "cs": "Czech",
    "da": "Danish",
    "nl": "Dutch",
    "et": "Estonian",
    "fi": "Finnish",
    "fr": "French",
    "de": "German",
    "hu": "Hungarian",
    "it": "Italian",
    "lv": "Latvian",
    "lt": "Lithuanian",
    "mk": "Macedonian",
    "nb": "Norwegian Bokmål",
    "pl": "Polish",
    "pt": "European Portuguese",
    "ro": "Romanian",
    "ru": "Russian",
    "sr": "Serbian in Cyrillic script",
    "sk": "Slovak",
    "sl": "Slovenian",
    "es": "Spanish",
    "sv": "Swedish",
    "tr": "Turkish",
    "uk": "Ukrainian",
}

_PLACEHOLDER = re.compile(r"\{\{([^{}]*)\}\}")


def placeholders(text: str) -> set[str]:
    """The names in {{...}}: the values the screen puts into the text."""
    return {name.strip() for name in _PLACEHOLDER.findall(text)}
