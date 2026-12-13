"""Centre or right-align display text with leading spaces. No HA imports.

Firmware 3.1.9 draws a display item's text from the left edge of its box; `align` only
anchors the box on the screen (tested on the device). So the value is padded instead.
Widths are estimates: Montserrat (LVGL's default font) advances in em, with the em the panel
preview uses, 2.5 % of the screen width per font size. Not measured on the device.
"""

from __future__ import annotations

EM_PER_FONTSIZE = 2.5  # % of the screen width
_DEFAULT = 0.6
_WIDTHS = {
    **dict.fromkeys(" ", 0.26),
    **dict.fromkeys(".,:;!|'", 0.24),
    **dict.fromkeys("ijl", 0.25),
    **dict.fromkeys("1frt", 0.36),
    **dict.fromkeys("°-/()", 0.4),
    **dict.fromkeys("↑↓", 0.5),
    **dict.fromkeys("abcdeghknopqsuvxyz", 0.56),
    **dict.fromkeys("ABCDEFGHIJKLNOPQRSTUVXYZ", 0.68),
    **dict.fromkeys("%w", 0.8),
    **dict.fromkeys("mMW", 0.92),
}


def text_width(text: str, fontsize: int) -> float:
    """Estimated width of `text` in % of the screen width."""
    return sum(_WIDTHS.get(char, _DEFAULT) for char in text) * EM_PER_FONTSIZE * fontsize


def aligned(value: str, label: str, unit: str, *, width: int, fontsize: int, align: str) -> str:
    """`value` with leading spaces so the line "value unit" sits centred or right in a box `width` %
    of the screen wide. Left, empty and too wide text is unchanged, and so is labelled text: the
    spaces would land between the label and the value."""
    if align == "left" or not value or label:
        return value
    line = " ".join(filter(None, (value, unit)))
    free = width - text_width(line, fontsize)
    if free <= 0:
        return value
    space = text_width(" ", fontsize)
    spaces = round(free / 2 / space) if align == "center" else int(free / space)  # right: never past the edge
    return " " * spaces + value
