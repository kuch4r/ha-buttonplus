"""Clock formats and template sources of Home widgets. No HA imports."""

from __future__ import annotations

from .settings import Widget

CLOCK_FORMAT = "%H:%M"
CLOCK_PRESETS = {"time": CLOCK_FORMAT, "time_12h": "%I:%M %p", "date": "%d.%m.%Y", "weekday": "%A"}


def clock_format(widget: Widget) -> str:
    """A preset name or any strftime format; weekday and month names are English."""
    fmt = widget.options.get("format", CLOCK_FORMAT)
    return CLOCK_PRESETS.get(fmt, fmt)


def template_source(widget: Widget) -> str:
    """HA strips a template, and reports its results under the stripped source."""
    return widget.options.get("template", "").strip()
