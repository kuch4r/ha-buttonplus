"""What a device needs from HA to render. No HA imports.

Templates, forecasts, persistent notifications and time granularity join in later steps.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Requirements:
    entities: frozenset[str] = frozenset()
    domains: frozenset[str] = frozenset()  # every entity of the domain, including ones added later

    def __or__(self, other: Requirements) -> Requirements:
        return Requirements(self.entities | other.entities, self.domains | other.domains)

    def __bool__(self) -> bool:
        return bool(self.entities or self.domains)
