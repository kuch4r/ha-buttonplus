"""Per-device runtime: what HA currently knows about one Button+ device."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from ..const import CONF_CONNECTORS, CONF_FIRMWARE, CONF_MACID, CONF_PSRAM
from ..core.apply_state import Event
from ..core.layout import Layout, LayoutError, parse_layout
from ..device_client import DeviceClient, DeviceError
from ..store import BackupStore, SettingsStore

if TYPE_CHECKING:
    from .applier import Applier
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
        self._config_listeners: list[Callable[[dict[str, Any]], None]] = []
        self.display: DisplayOutput | None = None
        self.applier: Applier | None = None
        self.store: SettingsStore

    @property
    def client(self) -> DeviceClient:
        return DeviceClient(async_get_clientsession(self._hass), self._entry.data[CONF_HOST])

    @property
    def firmware(self) -> str:
        return self._entry.data.get(CONF_FIRMWARE, "")

    @property
    def psram(self) -> bool:
        """`info.psram`, cached; V2 builds (`-V2`) are the PSRAM ones until the device is read."""
        return self._entry.data.get(CONF_PSRAM, self.firmware.endswith("-V2"))

    async def async_refresh(self, _now: datetime | None = None) -> None:
        """Read /config; on success, refresh the cached layout and firmware in the entry."""
        try:
            config = await self.client.get_config()
            layout = parse_layout(config["info"])
        except (DeviceError, LayoutError):
            self._set_online(False)
            return
        if config["info"]["macid"] != self._entry.data[CONF_MACID]:
            # Another device took over the address: ours is offline until a rescan finds it.
            self._set_online(False)
            return
        if layout != self.layout:
            # Entities (one event per button) follow the layout: rebuild them for the new one.
            self._hass.config_entries.async_schedule_reload(self._entry.entry_id)
        self.config, self.layout = config, layout
        info = config["info"]
        cached = {
            CONF_CONNECTORS: info["connectors"],
            CONF_FIRMWARE: info.get("firmware", ""),
            CONF_PSRAM: info.get("psram") is True,
        }
        if any(self._entry.data.get(key) != value for key, value in cached.items()):
            self._hass.config_entries.async_update_entry(self._entry, data={**self._entry.data, **cached})
        self._set_online(True)
        for config_listener in list(self._config_listeners):
            config_listener(config)

    async def async_restore_backup(self) -> None:
        """Put the original config back and leave the device alone until the next apply."""
        original = await BackupStore(self._hass, self._entry.data[CONF_MACID]).async_load()
        if original is None:
            raise HomeAssistantError("There is no backup of this device's original config")
        assert self.display is not None
        self.display.state.fire(Event.DETACH)  # before the push: nothing is published onto it
        try:
            await self.client.save_config(original)
        except DeviceError as err:
            raise HomeAssistantError(f"Could not restore the backup: {err}") from err

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def async_add_config_listener(self, listener: Callable[[dict[str, Any]], None]) -> CALLBACK_TYPE:
        """Called with every /config read from the device."""
        self._config_listeners.append(listener)
        return lambda: self._config_listeners.remove(listener)

    def _set_online(self, online: bool) -> None:
        changed = online != self.online
        self.online = online
        if changed:
            for listener in list(self._listeners):
                listener()
