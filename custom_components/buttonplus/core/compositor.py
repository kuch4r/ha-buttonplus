"""One colour per physical LED, mapped onto the per-page button slots. No HA imports.

Features, indicators and notifications never write an LED directly: they emit layers for a
physical output (button position + side). The highest priority wins, and on a tie the first
layer. Page 0 buttons are shown on every page, so only layers for every page can light them.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import IntEnum
from typing import Any

from .navigation import NAV_PAGE
from .topics import LED_SIDES, Topics, color_payload

OFF = 0


class Priority(IntEnum):
    FEATURE = 0
    INDICATOR = 1
    NOTIFICATION = 2
    NIGHT_OFF = 3


@dataclass(frozen=True)
class LedLayer:
    position: int
    side: str
    color: int
    priority: Priority
    page: int | None  # None: shown whatever page is on screen


def led_slots(compiled_buttons: Iterable[Mapping[str, Any]]) -> dict[tuple[int, int], str]:
    """(position, page) -> buttonid of every compiled button."""
    return {(b["position"], b["page"]): b["buttonid"] for b in compiled_buttons}


def compose(layers: Iterable[LedLayer], slots: Mapping[tuple[int, int], str]) -> dict[tuple[str, str], int]:
    """(buttonid, side) -> colour for every LED of every slot; unlit LEDs are off."""
    ordered = sorted(layers, key=lambda layer: -layer.priority)  # stable: first wins a tie
    composed: dict[tuple[str, str], int] = {}
    for (position, page), button in slots.items():
        for side in LED_SIDES:
            composed[(button, side)] = next(
                (
                    layer.color
                    for layer in ordered
                    if layer.position == position
                    and layer.side == side
                    and (layer.page is None or (page != NAV_PAGE and layer.page == page))
                ),
                OFF,
            )
    return composed


def led_payloads(composed: Mapping[tuple[str, str], int], topics: Topics) -> dict[str, str]:
    """The colour and on/off of every LED: the device keeps an LED that is off dark whatever its colour."""
    payloads: dict[str, str] = {}
    for (button, side), color in composed.items():
        payloads[topics.led_rgb_set(button, side)] = color_payload(color)
        payloads[topics.led_on_set(button, side)] = "0" if color == OFF else "1"
    return payloads
