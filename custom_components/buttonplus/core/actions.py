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


Action = SetPage | Wake | Acknowledge
