"""The interface every page feature implements. No HA imports.

Requirements, render and press handling join as the input collector lands (2.2+).
"""

from __future__ import annotations

from typing import Any, Protocol

from ..layout import Layout
from ..plan import PagePlan, Problem


class Feature(Protocol):
    type: str

    def validate(self, config: Any, layout: Layout) -> list[Problem]:
        """Feature-specific problems; `ref` is a slot on the page, or "" for the page itself."""
        ...

    def plan(self, config: Any, layout: Layout) -> PagePlan: ...
