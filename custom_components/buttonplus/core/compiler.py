"""Settings + layout + current device config -> the config to POST to /configsave. No HA imports.

The device config stays a raw dict: only owned sections and fields are replaced, so fields
this integration does not know (newer firmware, sensors, Wi-Fi) are posted back unchanged.
"""

from __future__ import annotations

import copy
from typing import Any

from .broker import owned_brokers
from .layout import Layout
from .settings import DeviceSettings

OWNED_SECTIONS = ("buttons", "displayitems")  # brokers: one owned entry, see owned_brokers


def compile_config(
    settings: DeviceSettings, layout: Layout, device_config: dict[str, Any], broker: dict[str, Any]
) -> dict[str, Any]:
    """The `configsave` body for `settings`; `device_config` (a GET /config response) is not modified.

    `broker` is the entry's broker (host, port, username, password) as the device must reach it.
    """
    compiled = {key: copy.deepcopy(value) for key, value in device_config.items() if key != "info"}
    compiled["buttons"] = _buttons(settings, layout)
    compiled["displayitems"] = _display_items(settings, layout)
    compiled["brokers"] = owned_brokers(compiled.get("brokers") or [], broker)
    return compiled


def _buttons(settings: DeviceSettings, layout: Layout) -> list[dict[str, Any]]:
    return []


def _display_items(settings: DeviceSettings, layout: Layout) -> list[dict[str, Any]]:
    return []
