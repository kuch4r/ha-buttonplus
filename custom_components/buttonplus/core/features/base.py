"""The interface every page feature implements. No HA imports.

Render and press handling join with the widget sources (2.4+).
"""

from __future__ import annotations

from typing import Any, Protocol

from ..layout import Layout
from ..plan import PagePlan, Problem
from ..requirements import Requirements


class Feature(Protocol):
    type: str

    def validate(self, config: Any, layout: Layout) -> list[Problem]:
        """Feature-specific problems; `ref` is a slot on the page, or "" for the page itself."""
        ...

    def requirements(self, config: Any) -> Requirements:
        """The HA states the page shows; a change to any other state does not render it."""
        ...

    def plan(self, config: Any, layout: Layout) -> PagePlan: ...
