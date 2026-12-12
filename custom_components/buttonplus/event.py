"""One event entity per physical button: `press` and `long_press`, with the page it was on."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ButtonPlusConfigEntry
from .core.presses import Gestures
from .core.topics import Press
from .entity import ButtonPlusEntity
from .runtime.press_router import press_signal


async def async_setup_entry(
    hass: HomeAssistant, entry: ButtonPlusConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(ButtonEvent(entry, position) for position in entry.runtime_data.layout.buttons)


class ButtonEvent(ButtonPlusEntity, EventEntity):
    _attr_translation_key = "button"
    _attr_event_types = ["press", "long_press"]

    def __init__(self, entry: ButtonPlusConfigEntry, position: int) -> None:
        super().__init__(entry, entry.runtime_data, f"button-{position}")
        self._entry_id = entry.entry_id
        self._position = str(position)
        self._gestures = Gestures()
        self._attr_translation_placeholders = {"position": self._position}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, press_signal(self._entry_id), self._pressed))

    @callback
    def _pressed(self, button: str, press: Press) -> None:
        position, _, page = button.partition("-")
        if position != self._position or (gesture := self._gestures.event(press)) is None:
            return
        self._trigger_event(gesture, {"page": int(page)})
        self.async_write_ha_state()
