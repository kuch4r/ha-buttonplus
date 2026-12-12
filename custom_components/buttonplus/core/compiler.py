"""Settings + layout + current device config -> the config to POST to /configsave. No HA imports.

The device config stays a raw dict: only owned sections and fields are replaced, so fields
this integration does not know (newer firmware, sensors, Wi-Fi) are posted back unchanged.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from .broker import owned_brokers
from .layout import Layout
from .navigation import HOME_PAGE, NAV_PAGE, Nav, nav_buttons, nav_buttons_present
from .settings import DeviceSettings, Navigation, Widget

OWNED_SECTIONS = ("buttons", "displayitems")  # brokers: one owned entry, see owned_brokers
# 1.12.3 fixed reboots with more than about 20 display items; 3.x limits are not measured yet.
MAX_DISPLAY_ITEMS = 20
# Only align 1 (centre) is in a real config so far; 0/2 for left/right is an assumption.
_ALIGN = {"left": 0, "center": 1, "right": 2}
_CHEVRON = {Nav.PREVIOUS: "19,4 11,12 19,20", Nav.NEXT: "11,4 19,12 11,20"}


@dataclass(frozen=True)
class Problem:
    """Something the settings ask for that cannot be compiled; `ref` names the page or slot."""

    code: str
    ref: str


def validate(settings: DeviceSettings, layout: Layout) -> list[Problem]:
    """Problems with `settings` on this layout. Items over the limit or without a display are not compiled."""
    widgets = settings.home.widgets
    if widgets and not layout.has_display:
        return [Problem("no_display", "home")]
    problems = [Problem("widget_overflow", f"home/{w.id}") for w in widgets if w.x + w.width > 100]
    if len(widgets) > MAX_DISPLAY_ITEMS:
        problems.append(Problem("too_many_display_items", "home"))
    navigation = settings.general.navigation
    if navigation != Navigation() and not nav_buttons_present(layout, navigation):
        problems.append(Problem("nav_button_missing", "general/navigation"))
    return problems


def slot_map(settings: DeviceSettings, layout: Layout) -> dict[str, str]:
    """Slot name (`home/<widget id>`) -> displayitemid, for publishing values."""
    return {f"home/{w.id}": item_id for item_id, w in _home_items(settings, layout)}


def compile_config(
    settings: DeviceSettings, layout: Layout, device_config: dict[str, Any], broker: dict[str, Any]
) -> dict[str, Any]:
    """The `configsave` body for `settings`; `device_config` (a GET /config response) is not modified.

    `broker` is the entry's broker (host, port, username, password) as the device must reach it.
    """
    compiled = {key: copy.deepcopy(value) for key, value in device_config.items() if key != "info"}
    compiled["buttons"] = buttons(settings, layout)
    compiled["displayitems"] = display_items(settings, layout)
    compiled["brokers"] = owned_brokers(compiled.get("brokers") or [], broker)
    return compiled


def buttons(settings: DeviceSettings, layout: Layout) -> list[dict[str, Any]]:
    return [
        _nav_button(button, nav) for button, nav in nav_buttons(layout, settings.general.navigation).items()
    ]


def _nav_button(button: str, nav: Nav) -> dict[str, Any]:
    svg = (
        '<svg width="60" height="60" viewBox="0 0 30 24">'
        f'<polyline points="{_CHEVRON[nav]}" fill="none" stroke="#fff" stroke-width="3"/></svg>'
    )
    return {
        "buttonid": button,
        "position": int(button.split("-")[0]),
        "page": NAV_PAGE,
        "label": "",
        "toplabel": "",
        "svg": svg,
        "longdelay": 40,
        "longrepeat": 15,
        "topics": [],
        "leds": [{"frontwall": side, "onrgb": 0, "topics": []} for side in ("front", "wall")],
    }


def _home_items(settings: DeviceSettings, layout: Layout) -> list[tuple[str, Widget]]:
    if not layout.has_display:
        return []
    return [(str(index), w) for index, w in enumerate(settings.home.widgets[:MAX_DISPLAY_ITEMS])]


def display_items(settings: DeviceSettings, layout: Layout) -> list[dict[str, Any]]:
    return [
        {
            "displayitemid": item_id,
            "x": w.x,
            "y": w.y,
            "page": HOME_PAGE,
            "boxtype": 0,
            "fontsize": w.fontsize,
            "align": _ALIGN[w.align],
            "width": w.width,
            "label": w.options.get("label", ""),
            "unit": w.options.get("unit", ""),
            "round": w.options.get("round"),
            "topics": [],
        }
        for item_id, w in _home_items(settings, layout)
    ]
