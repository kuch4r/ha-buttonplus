"""The page model the panel preview draws. No HA imports.

Built from the same compiler and renderer as the device output, so the preview shows
exactly the items, buttons and values the device gets.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .compiler import _ALIGN, buttons, display_items
from .inputs import Inputs
from .layout import Layout
from .render import render
from .settings import DeviceSettings
from .topics import Topics

_ALIGN_NAME = {code: name for name, code in _ALIGN.items()}
_ITEM_FIELDS = ("displayitemid", "page", "x", "y", "width", "fontsize", "label", "unit")
_BUTTON_FIELDS = ("buttonid", "position", "page", "label", "toplabel", "svg")
_TOPICS = Topics("preview")


def page_model(
    settings: DeviceSettings, layout: Layout, now: datetime, inputs: Inputs | None = None
) -> tuple[dict[str, Any], datetime | None]:
    """Module arrangement, display items with their current value, and buttons, for all pages.

    Also returns when the model changes by time alone (the clock), like `render`.
    """
    rendered = render(settings, layout, _TOPICS, now, inputs)
    values = rendered.desired
    model = {
        "connectors": [int(module.type) for module in layout.modules],
        "items": [
            {
                **{key: item[key] for key in _ITEM_FIELDS},
                "align": _ALIGN_NAME[item["align"]],
                "value": values.get(_TOPICS.item_value_set(item["displayitemid"]), ""),
            }
            for item in display_items(settings, layout)
        ],
        "buttons": [{key: button[key] for key in _BUTTON_FIELDS} for button in buttons(settings, layout)],
    }
    return model, rendered.next_wakeup
