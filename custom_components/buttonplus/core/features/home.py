"""Home: free-layout widgets, one display item each. No HA imports."""

from __future__ import annotations

from ..layout import Layout
from ..plan import ItemPlan, PagePlan, Problem
from ..requirements import Requirements
from ..settings import HomeSettings


class Home:
    type = "home"

    def validate(self, config: HomeSettings, layout: Layout) -> list[Problem]:
        return []

    def requirements(self, config: HomeSettings) -> Requirements:
        return Requirements(
            entities=frozenset(w.options["entity"] for w in config.widgets if w.options.get("entity"))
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


HOME = Home()
