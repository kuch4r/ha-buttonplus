"""What a device needs from HA to render. No HA imports.

Forecasts and time granularity join in later steps.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Requirements:
    entities: frozenset[str] = frozenset()
    domains: frozenset[str] = frozenset()  # every entity of the domain, including ones added later
    templates: frozenset[str] = frozenset()  # template sources; HA renders them, the core sees results
    notifications: bool = False  # HA persistent notifications

    def __or__(self, other: Requirements) -> Requirements:
        return Requirements(
            self.entities | other.entities,
            self.domains | other.domains,
            self.templates | other.templates,
            self.notifications or other.notifications,
        )

    def __bool__(self) -> bool:
        return bool(self.entities or self.domains or self.templates or self.notifications)
