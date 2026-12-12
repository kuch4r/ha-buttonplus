"""What a feature puts on its page: display items with named slots. No HA imports.

Plans are static (compiled into the device config); values reach the slots over MQTT.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Problem:
    """Something the settings ask for that cannot be compiled; `ref` names the page or slot."""

    code: str
    ref: str


@dataclass(frozen=True)
class ItemPlan:
    """One display item; position and width in percent of the screen. `slot` is unique on the page."""

    slot: str
    x: int
    y: int
    width: int
    fontsize: int
    align: str
    label: str = ""
    unit: str = ""
    round: int | None = None

    @property
    def height(self) -> int:
        """Assumed: 10 % of the screen height per font size step (a real config stacks size 5 over 4)."""
        return self.fontsize * 10

    def overlaps(self, other: ItemPlan) -> bool:
        return (
            self.x < other.x + other.width
            and other.x < self.x + self.width
            and self.y < other.y + other.height
            and other.y < self.y + self.height
        )


@dataclass(frozen=True)
class PagePlan:
    items: tuple[ItemPlan, ...] = ()
