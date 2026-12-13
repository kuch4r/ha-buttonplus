"""What a device needs from HA to render. No HA imports.

Time granularity joins in a later step.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Requirements:
    entities: frozenset[str] = frozenset()
    domains: frozenset[str] = frozenset()  # every entity of the domain, including ones added later
    templates: frozenset[str] = frozenset()  # template sources; HA renders them, the core sees results
    notifications: bool = False  # HA persistent notifications
    forecasts: frozenset[str] = frozenset()  # weather entities whose forecast is followed

    def __or__(self, other: Requirements) -> Requirements:
        return Requirements(
            self.entities | other.entities,
            self.domains | other.domains,
            self.templates | other.templates,
            self.notifications or other.notifications,
            self.forecasts | other.forecasts,
        )

    def __bool__(self) -> bool:
        return bool(self.entities or self.domains or self.templates or self.notifications or self.forecasts)
