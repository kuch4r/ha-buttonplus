"""Connectivity: the one entity that stays available while the device is offline."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ButtonPlusConfigEntry
from .entity import ButtonPlusEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ButtonPlusConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([Connectivity(entry, entry.runtime_data, "connectivity")])


class Connectivity(ButtonPlusEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self._runtime.online
