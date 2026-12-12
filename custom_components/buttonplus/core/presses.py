"""Press pipeline. No Home Assistant imports.

Stages in order, the first match consumes the press: wake (screen off) > acknowledge
(a press-to-clear notification is active) > navigation > feature (an indicator's action). Only `click` acts:
a long press sends click and then repeated longpress, so acting on more would repeat it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from .actions import Acknowledge, Action, CallService, SetPage, Wake
from .compiler import shown_indicators
from .layout import Layout
from .navigation import HOME_PAGE, Nav, page_after
from .settings import DeviceSettings, Indicator
from .topics import Press, button_id


@dataclass(frozen=True)
class PressInput:
    button: str
    event: Press
    page: int | None
    nav: Mapping[str, Nav]
    order: tuple[int, ...]
    screen_off: bool = False
    pending_ack: str | None = None
    actions: Mapping[str, Action] = field(default_factory=dict)


def route(press: PressInput) -> list[Action]:
    if press.event is not Press.CLICK:
        return []
    if press.screen_off:
        return [Wake()]
    if press.pending_ack is not None:
        return [Acknowledge(press.pending_ack)]
    if (nav := press.nav.get(press.button)) is not None:
        return [SetPage(page_after(press.page, nav, press.order))]
    if (action := press.actions.get(press.button)) is not None:
        return [action]
    return []


def feature_actions(settings: DeviceSettings, layout: Layout) -> dict[str, Action]:
    """Compiled button id -> what its click does, for the buttons that have an action."""
    return {
        button_id(i.button, HOME_PAGE): action
        for i in shown_indicators(settings, layout)
        if (action := indicator_action(i)) is not None
    }


def indicator_action(indicator: Indicator) -> Action | None:
    action = indicator.action
    if action.kind == "toggle":
        entity = action.entity or indicator.condition.entity
        return CallService("homeassistant", "toggle", entity) if entity else None
    if action.kind == "run":
        return CallService(action.entity.split(".")[0], "turn_on", action.entity)
    if action.kind == "page":
        return SetPage(action.page)
    return None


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
