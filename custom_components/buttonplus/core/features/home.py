"""Home: free-layout widgets, one display item each. No HA imports."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

from ..clock import clock_format
from ..glyphs import charset, drawable
from ..layout import Layout
from ..plan import ItemPlan, PagePlan, Problem
from ..requirements import Requirements
from ..settings import HomeSettings, Widget

# %c, %X, %T, %r include seconds; %s is seconds since the epoch.
_DIRECTIVE = re.compile(r"%(?:%|[-_0^#]*\d*[EO]?([A-Za-z]))")  # flags, width, E/O modifier
_SUB_MINUTE = frozenset("SfcXTrs")
# Every weekday, morning and evening, so names and AM/PM are all checked against the font;
# with a zone, as rendered, so %Z and %z produce text too.
_SAMPLES = tuple(
    datetime(2026, 1, 5, hour, tzinfo=UTC) + timedelta(days=day) for day in range(7) for hour in (9, 21)
)


class Home:
    type = "home"

    def validate(self, config: HomeSettings, layout: Layout) -> list[Problem]:
        clocks = [w for w in config.widgets if w.source == "clock"]
        return [Problem("clock_seconds", w.id) for w in clocks if _shows_seconds(w)] + [
            Problem("clock_undrawable", w.id) for w in clocks if _clock_undrawable(w)
        ]

    def requirements(self, config: HomeSettings) -> Requirements:
        return Requirements(
            entities=frozenset(w.options["entity"] for w in config.widgets if w.options.get("entity")),
            templates=frozenset(
                w.options["template"]
                for w in config.widgets
                if w.source == "template" and w.options.get("template")
            ),
        )

    def plan(self, config: HomeSettings, layout: Layout) -> PagePlan:
        return PagePlan(
            items=tuple(
                ItemPlan(
                    slot=w.id,
                    x=w.x,
                    y=w.y,
                    width=w.width,
                    fontsize=w.fontsize,
                    align=w.align,
                    label=w.options.get("label", ""),
                    unit=w.options.get("unit", ""),
                    round=w.options.get("round"),
                )
                for w in config.widgets
            )
        )


def _shows_seconds(widget: Widget) -> bool:
    return any(code in _SUB_MINUTE for code in _DIRECTIVE.findall(clock_format(widget)))


def _clock_undrawable(widget: Widget) -> bool:
    fmt, glyphs = clock_format(widget), charset(widget.fontsize)
    return any(drawable(sample.strftime(fmt), glyphs)[1] for sample in _SAMPLES)


HOME = Home()
