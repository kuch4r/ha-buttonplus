"""The HA states a render sees, resolved from Requirements by the input collector. No HA imports."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class EntityState:
    state: str
    attributes: Mapping[str, Any]


@dataclass(frozen=True)
class Inputs:
    states: Mapping[str, EntityState] = field(default_factory=dict)

    def state(self, entity_id: str) -> EntityState | None:
        return self.states.get(entity_id)

    def domain(self, domain: str) -> dict[str, EntityState]:
        prefix = f"{domain}."
        return {entity_id: s for entity_id, s in self.states.items() if entity_id.startswith(prefix)}
