"""Per-device runtime: what HA currently knows about one Button+ device."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from ..const import CONF_CONNECTORS, CONF_FIRMWARE, CONF_MACID
from ..core.layout import Layout, LayoutError, parse_layout
from ..device_client import DeviceClient, DeviceError

if TYPE_CHECKING:
    from .display import DisplayOutput


class DeviceRuntime:
    """Online state and layout of one device; the layout survives the device being offline."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self._hass = hass
        self._entry = entry
        self.online = False
        self.config: dict[str, Any] | None = None
        self.layout: Layout = parse_layout({"connectors": entry.data[CONF_CONNECTORS]})
        self._listeners: list[Callable[[], None]] = []
        self.display: DisplayOutput | None = None

    @property
    def firmware(self) -> str:
        return self._entry.data.get(CONF_FIRMWARE, "")

    async def async_refresh(self, _now: datetime | None = None) -> None:
        """Read /config; on success, refresh the cached layout and firmware in the entry."""
        client = DeviceClient(async_get_clientsession(self._hass), self._entry.data[CONF_HOST])
        try:
            config = await client.get_config()
            layout = parse_layout(config["info"])
        except (DeviceError, LayoutError):
            self._set_online(False)
            return
        if config["info"]["macid"] != self._entry.data[CONF_MACID]:
            # Another device took over the address: ours is offline until a rescan finds it.
            self._set_online(False)
            return
        self.config, self.layout = config, layout
        info = config["info"]
        cached = {CONF_CONNECTORS: info["connectors"], CONF_FIRMWARE: info.get("firmware", "")}
        if any(self._entry.data.get(key) != value for key, value in cached.items()):
            self._hass.config_entries.async_update_entry(self._entry, data={**self._entry.data, **cached})
        self._set_online(True)

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def _set_online(self, online: bool) -> None:
        changed = online != self.online
        self.online = online
        if changed:
            for listener in list(self._listeners):
                listener()
