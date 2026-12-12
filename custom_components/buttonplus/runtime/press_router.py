"""HA glue for presses: page tracking, the press signal, the core pipeline, its actions."""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send

from ..const import DOMAIN
from ..core.actions import SetPage, Wake
from ..core.layout import Layout
from ..core.navigation import nav_buttons, pages
from ..core.presses import PressInput, route
from ..core.settings import DeviceSettings
from ..core.topics import Press
from .page_tracker import PageTracker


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
    ) -> None:
        self._hass = hass
        self._signal = press_signal(entry_id)
        self._pages = pages_
        self._set_page = set_page
        self._wake = wake

    @callback
    def handle(
        self,
        button: str,
        press: Press,
        layout: Layout,
        settings: DeviceSettings | None,
        *,
        screen_off: bool = False,
    ) -> None:
        """`settings` are the applied ones; None while nothing may be published."""
        self._pages.press(button)
        async_dispatcher_send(self._hass, self._signal, button, press)
        if settings is None:
            return
        actions = route(
            PressInput(
                button=button,
                event=press,
                page=self._pages.page,
                nav=nav_buttons(layout, settings.general.navigation),
                order=pages(settings),
                screen_off=screen_off,
            )
        )
        for action in actions:
            if isinstance(action, SetPage):
                self._set_page(action.page)
            elif isinstance(action, Wake):
                self._wake()
