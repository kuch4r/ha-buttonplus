"""What HA shows on the device right now: settings + layout + `now` -> desired topics.

Pure; time is an input. `next_wakeup` is when the output changes by time alone (the
clock), so the runtime schedules exactly one timer. Widgets that need HA inputs
(entity, weather, template) join with the input collector.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .compiler import slot_map
from .layout import Layout
from .settings import DeviceSettings
from .topics import Topics

CLOCK_FORMAT = "%H:%M"


@dataclass(frozen=True)
class Render:
    desired: dict[str, str]
    next_wakeup: datetime | None


def render(settings: DeviceSettings, layout: Layout, topics: Topics, now: datetime) -> Render:
    slots = slot_map(settings, layout)
    desired: dict[str, str] = {}
    next_wakeup: datetime | None = None
    for widget in settings.home.widgets:
        item = slots.get(f"home/{widget.id}")
        if item is None or widget.source != "clock":
            continue
        desired[topics.item_value_set(item)] = now.strftime(widget.options.get("format", CLOCK_FORMAT))
        next_wakeup = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
    return Render(desired, next_wakeup)
