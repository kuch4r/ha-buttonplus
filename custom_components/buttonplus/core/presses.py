"""Press pipeline. No Home Assistant imports.

Stages in order, the first match consumes the press: wake (screen off) > acknowledge
(a press-to-clear notification is active) > navigation > feature. Only `click` acts:
a long press sends click and then repeated longpress, so acting on more would repeat it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from .actions import Acknowledge, Action, SetPage, Wake
from .navigation import Nav, page_after
from .topics import Press


@dataclass(frozen=True)
class PressInput:
    button: str
    event: Press
    page: int | None
    nav: Mapping[str, Nav]
    order: tuple[int, ...]
    screen_off: bool = False
    pending_ack: str | None = None


def route(press: PressInput) -> list[Action]:
    if press.event is not Press.CLICK:
        return []
    if press.screen_off:
        return [Wake()]
    if press.pending_ack is not None:
        return [Acknowledge(press.pending_ack)]
    if (nav := press.nav.get(press.button)) is not None:
        return [SetPage(page_after(press.page, nav, press.order))]
    return []  # feature actions arrive with the features


class Gestures:
    """One button's raw events as the gestures users automate on: `press` or `long_press`.

    A hold repeats `longpress` about every 20 ms; only the first one of a hold counts.
    """

    def __init__(self) -> None:
        self._held = False

    def event(self, press: Press) -> str | None:
        if press is Press.SHORT:
            return "press"
        if press is Press.LONG and not self._held:
            self._held = True
            return "long_press"
        if press in (Press.CLICK, Press.RELEASE):
            self._held = False
        return None
