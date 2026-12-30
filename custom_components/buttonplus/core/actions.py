"""What a press asks the runtime to do. No Home Assistant imports."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SetPage:
    page: int


@dataclass(frozen=True)
class Wake:
    """Restore the screen brightness."""


@dataclass(frozen=True)
class Acknowledge:
    rule: str


@dataclass(frozen=True)
class SetLocal:
    """Update one page's ephemeral local state (e.g. optimistic thermostat target)."""

    page: str
    value: Mapping[str, Any]


@dataclass(frozen=True)
class CallService:
    domain: str
    service: str
    entity_id: str
    data: Mapping[str, Any] = field(default_factory=dict)


Action = SetPage | Wake | Acknowledge | SetLocal | CallService
