"""The page model the panel preview draws. No HA imports.

Built from the same compiler and renderer as the device output, so the preview shows
exactly the items, buttons and values the device gets.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from .compiler import _ALIGN, buttons, display_items, slot_map
from .inputs import Inputs
from .layout import Layout
from .notifications import Notice
from .render import render
from .settings import DeviceSettings
from .topics import LED_SIDES, Topics

_ALIGN_NAME = {code: name for name, code in _ALIGN.items()}
_ITEM_FIELDS = ("displayitemid", "page", "x", "y", "width", "fontsize", "label", "unit")
_BUTTON_FIELDS = ("buttonid", "position", "page", "label", "toplabel", "svg")
_TOPICS = Topics("preview")


def page_model(
    settings: DeviceSettings,
    layout: Layout,
    now: datetime,
    inputs: Inputs | None = None,
    notices: Mapping[str, Notice] | None = None,
) -> tuple[dict[str, Any], datetime | None]:
    """Module arrangement, display items with their current value, and buttons, for all pages.

    Also returns when the model changes by time alone (the clock), like `render`.
    """
    rendered = render(settings, layout, _TOPICS, now, inputs, notices)
    values = rendered.desired
    slots = {item_id: slot for slot, item_id in slot_map(settings, layout).items()}
    model = {
        "connectors": [int(module.type) for module in layout.modules],
        "items": [
            {
                **{key: item[key] for key in _ITEM_FIELDS},
                "slot": slots[item["displayitemid"]],  # e.g. home/<widget id>, for the editor
                "align": _ALIGN_NAME[item["align"]],
                "value": values.get(_TOPICS.item_value_set(item["displayitemid"]), ""),
            }
            for item in display_items(settings, layout)
        ],
        "buttons": [_button(button, values) for button in buttons(settings, layout)],
    }
    return model, rendered.next_wakeup


def _button(button: dict[str, Any], values: dict[str, str]) -> dict[str, Any]:
    """With the label and LED colours HA sends; `leds` only for LEDs HA drives."""
    model = {key: button[key] for key in _BUTTON_FIELDS}
    model["label"] = values.get(_TOPICS.button_label_set(button["buttonid"]), button["label"])
    leds = {
        side: values[topic]
        for side in LED_SIDES
        if (topic := _TOPICS.led_rgb_set(button["buttonid"], side)) in values
    }
    if leds:
        model["leds"] = leds
    return model
