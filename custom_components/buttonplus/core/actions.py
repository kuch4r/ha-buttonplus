"""What a press asks the runtime to do. No Home Assistant imports."""

from __future__ import annotations

from dataclasses import dataclass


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
class CallService:
    domain: str
    service: str
    entity_id: str


Action = SetPage | Wake | Acknowledge | CallService
