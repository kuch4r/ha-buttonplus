"""Base entity: one HA device per Button+, unavailable while the device is offline."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import CONF_MACID, DOMAIN
from .runtime import DeviceRuntime


class ButtonPlusEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: ConfigEntry, runtime: DeviceRuntime, key: str) -> None:
        self._runtime = runtime
        macid = entry.data[CONF_MACID]
        self._attr_unique_id = f"{macid}-{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, macid)},
            name=entry.title,
            manufacturer="Button+",
            model="Button+",
            sw_version=runtime.firmware or None,
            configuration_url=f"http://{entry.data[CONF_HOST]}/",
        )

    @property
    def available(self) -> bool:
        return self._runtime.online

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._runtime.async_add_listener(self.async_write_ha_state))
