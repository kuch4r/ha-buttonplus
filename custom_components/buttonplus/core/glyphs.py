"""Which characters the device fonts can draw, and transliteration of the rest. No HA imports.

Source: firmware 1.12.2 release notes ("Added these symbols: ... (for small font sizes),
APM°FC/ for larger font sizes"). Not measured on 3.x yet; the font size from which the large
set applies and its base characters are assumptions to settle on the real device.
The degree sign is listed there but the 3.x device does not draw it, so it is left out ("°C" -> "C").
"""

from __future__ import annotations

import string
import unicodedata

SMALL = frozenset(string.printable[:-5]) | frozenset("³€$£øØÅåæÆéèêàâïîôöùûüçäüßÄÖÜë↑↓")
LARGE = frozenset(string.digits + " :.,-") | frozenset("APMFC/")
LARGE_FONT_FROM = 5

_REPLACE = {
    "ł": "l",
    "Ł": "L",
    "đ": "d",
    "Đ": "D",
    "ı": "i",
    "œ": "oe",
    "Œ": "OE",
    "–": "-",
    "—": "-",
    "‘": "'",
    "’": "'",
    "“": '"',
    "”": '"',
    "„": '"',
    "…": "...",
    "×": "x",
    "µ": "u",  # HA's PM unit is µg/m³
    "μ": "u",
    "\u00a0": " ",
    "°": "",
    "℃": "C",
    "℉": "F",
}


def charset(fontsize: int) -> frozenset[str]:
    return LARGE if fontsize >= LARGE_FONT_FROM else SMALL


def drawable(text: str, glyphs: frozenset[str] = SMALL) -> tuple[str, str]:
    """(`text` with what can be transliterated replaced, characters that cannot be drawn dropped)."""
    out: list[str] = []
    missing: list[str] = []
    for char in unicodedata.normalize("NFC", text):
        if char in glyphs:
            out.append(char)
            continue
        if unicodedata.combining(char):  # an accent with no composed form: draw the base letter only
            continue
        if char in _REPLACE:
            plain = _REPLACE[char]
        else:
            decomposed = unicodedata.normalize("NFKD", char)
            plain = "".join(c for c in decomposed if not unicodedata.combining(c)) or char
        if all(c in glyphs for c in plain):
            out.append(plain)
        else:
            missing.append(char)
    return "".join(out), "".join(missing)
