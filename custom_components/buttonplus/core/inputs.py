"""The HA states a render sees, resolved from Requirements by the input collector. No HA imports."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from .plan import Problem


@dataclass(frozen=True)
class EntityState:
    state: str
    attributes: Mapping[str, Any]


@dataclass(frozen=True)
class Notification:
    id: str
    title: str | None
    message: str


@dataclass(frozen=True)
class Inputs:
    states: Mapping[str, EntityState] = field(default_factory=dict)
    templates: Mapping[str, str] = field(default_factory=dict)  # source -> rendered result
    template_errors: Mapping[str, str] = field(default_factory=dict)  # source -> error message
    notifications: Mapping[str, Notification] = field(default_factory=dict)

    def state(self, entity_id: str) -> EntityState | None:
        return self.states.get(entity_id)

    def template(self, source: str) -> str | None:
        """The rendered result; None while it has none or its last render failed."""
        return self.templates.get(source)

    def domain(self, domain: str) -> dict[str, EntityState]:
        prefix = f"{domain}."
        return {entity_id: s for entity_id, s in self.states.items() if entity_id.startswith(prefix)}


def template_problems(inputs: Inputs) -> list[Problem]:
    """A failing template is reported, not raised: the rest of the device keeps rendering."""
    return [Problem("template_error", source) for source in sorted(inputs.template_errors)]
