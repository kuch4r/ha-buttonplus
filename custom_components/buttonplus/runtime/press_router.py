"""HA glue for presses: page tracking, the press signal, the core pipeline, its actions."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from typing import Any

import voluptuous as vol
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util import dt as dt_util

from ..const import DOMAIN
from ..core.actions import Acknowledge, CallService, SetLocal, SetPage, Wake
from ..core.inputs import Inputs
from ..core.layout import Layout
from ..core.navigation import nav_buttons, pages
from ..core.presses import PressInput, page_actions, page_repeat_actions, route
from ..core.settings import DeviceSettings
from ..core.topics import Press
from .page_tracker import PageTracker

_LOGGER = logging.getLogger(__name__)


def press_signal(entry_id: str) -> str:
    """Dispatcher signal sent with `(button, press)` for every press, whatever consumes it."""
    return f"{DOMAIN}_press_{entry_id}"


class PressRouter:
    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        pages_: PageTracker,
        set_page: Callable[[int], None],
        wake: Callable[[], None],
        acknowledge: Callable[[str], None],
        set_local: Callable[[str, Mapping[str, Any]], None] | None = None,
    ) -> None:
        self._hass = hass
        self._signal = press_signal(entry_id)
        self._pages = pages_
        self._set_page = set_page
        self._wake = wake
        self._acknowledge = acknowledge
        self._set_local = set_local
        self._suppressed_holds: set[str] = set()

    @callback
    def handle(
        self,
        button: str,
        press: Press,
        layout: Layout,
        settings: DeviceSettings | None,
        *,
        screen_off: bool = False,
        pending_ack: str | None = None,
        inputs: Inputs | None = None,
        local: Mapping[str, Mapping[str, Any]] | None = None,
    ) -> None:
        """`settings` are the applied ones; None while nothing may be published."""
        self._pages.press(button)
        async_dispatcher_send(self._hass, self._signal, button, press)
        if press is Press.RELEASE:
            self._suppressed_holds.discard(button)
        if settings is None:
            return
        if press is Press.LONG and button in self._suppressed_holds:
            return
        now = dt_util.utcnow()
        actions = route(
            PressInput(
                button=button,
                event=press,
                page=self._pages.page,
                nav=nav_buttons(layout, settings.general.navigation),
                order=pages(settings),
                screen_off=screen_off,
                pending_ack=pending_ack,
                actions=page_actions(settings, layout, inputs, local, now=now),
                repeat_actions=page_repeat_actions(settings, layout, inputs, local, now=now),
            )
        )
        if press is Press.CLICK:
            if any(isinstance(a, Wake | Acknowledge) for a in actions):
                self._suppressed_holds.add(button)
            else:
                self._suppressed_holds.discard(button)
        for action in actions:
            if isinstance(action, SetPage):
                self._set_page(action.page)
            elif isinstance(action, Wake):
                self._wake()
            elif isinstance(action, Acknowledge):
                self._acknowledge(action.rule)
            elif isinstance(action, SetLocal) and self._set_local is not None:
                self._set_local(action.page, action.value)
            elif isinstance(action, CallService):
                self._hass.async_create_task(self._call(action, button))

    async def _call(self, action: CallService, button: str) -> None:
        """A failing call (entity gone, script error) is logged; the press is not retried."""
        try:
            await self._hass.services.async_call(
                action.domain,
                action.service,
                {"entity_id": action.entity_id, **action.data},
                blocking=True,
                context=Context(),
            )
        except (HomeAssistantError, vol.Invalid) as err:
            _LOGGER.warning(
                "Button %s: %s.%s on %s failed: %s",
                button,
                action.domain,
                action.service,
                action.entity_id,
                err,
            )
