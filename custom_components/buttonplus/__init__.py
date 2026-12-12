"""Button+ for Home Assistant: configures and drives Button+ displays over HTTP and MQTT."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.components import mqtt
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.typing import ConfigType

from .const import CONF_BROKER, CONF_MACID, DOMAIN
from .http import BackupView
from .panel import async_add_panel, async_remove_panel_if_last
from .runtime import DeviceRuntime
from .runtime.applier import Applier
from .runtime.display import DisplayOutput
from .runtime.repair import DriftWatcher, MissingEntityWatcher, missing_issue_id
from .store import BackupStore, NoticeStore, SettingsStore
from .websocket_api import async_register as async_register_websocket
from .websocket_api import unloaded_signal

PLATFORMS = [Platform.BINARY_SENSOR, Platform.EVENT, Platform.NUMBER, Platform.SELECT, Platform.UPDATE]
POLL_INTERVAL = timedelta(minutes=1)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type ButtonPlusConfigEntry = ConfigEntry[DeviceRuntime]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    hass.http.register_view(BackupView())
    async_register_websocket(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ButtonPlusConfigEntry) -> bool:
    """Set up a Button+ device; an unreachable device is not a reason to retry, missing MQTT is."""
    if not await mqtt.async_wait_for_mqtt_client(hass):
        raise ConfigEntryNotReady("MQTT is not available")
    runtime = DeviceRuntime(hass, entry)
    entry.runtime_data = runtime
    store = SettingsStore(hass, entry.entry_id)
    await store.async_load()
    runtime.store = store
    runtime.display = DisplayOutput(hass, entry, runtime, store)
    state = runtime.display.state
    runtime.applier = Applier(
        runtime.client, store, entry.data[CONF_BROKER], state=state, macid=entry.data[CONF_MACID]
    )
    drift = DriftWatcher(hass, entry, store, state)
    entry.async_on_unload(drift.unsub)
    entry.async_on_unload(runtime.async_add_config_listener(drift.check))
    entry.async_on_unload(MissingEntityWatcher(hass, entry, store, state).stop)
    await runtime.async_refresh()
    await runtime.display.async_start()
    entry.async_on_unload(runtime.display.async_stop)
    entry.async_on_unload(async_track_time_interval(hass, runtime.async_refresh, POLL_INTERVAL))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await async_add_panel(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ButtonPlusConfigEntry) -> bool:
    """Unload a Button+ config entry."""
    async_dispatcher_send(hass, unloaded_signal(entry.entry_id))
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    async_remove_panel_if_last(hass, entry)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ButtonPlusConfigEntry) -> None:
    """Removing the device from HA also deletes its backup and settings."""
    await BackupStore(hass, entry.data[CONF_MACID]).async_remove()
    await SettingsStore(hass, entry.entry_id).async_remove()
    await NoticeStore(hass, entry.entry_id).async_remove()
    ir.async_delete_issue(hass, DOMAIN, missing_issue_id(entry))
