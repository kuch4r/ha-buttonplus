"""The device brightness; setting it holds that level until the next day or night start."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ButtonPlusConfigEntry
from .const import DOMAIN
from .entity import ButtonPlusEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ButtonPlusConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([BrightnessNumber(entry)])


class BrightnessNumber(ButtonPlusEntity, NumberEntity):
    _attr_translation_key = "brightness"
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    def __init__(self, entry: ButtonPlusConfigEntry) -> None:
        super().__init__(entry, entry.runtime_data, "brightness")
        self._display = entry.runtime_data.display

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._display.add_brightness_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> int | None:
        return self._display.brightness

    async def async_set_native_value(self, value: float) -> None:
        if not self._display.state.machine.publishing or not self._display.applied:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="not_publishing")
        self._display.set_brightness(round(value))
