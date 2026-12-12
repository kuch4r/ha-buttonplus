"""Button+ for Home Assistant: configures and drives Button+ displays over HTTP and MQTT."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.components import mqtt
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.event import async_track_time_interval

from .runtime import DeviceRuntime

PLATFORMS = [Platform.BINARY_SENSOR]
POLL_INTERVAL = timedelta(minutes=1)

type ButtonPlusConfigEntry = ConfigEntry[DeviceRuntime]


async def async_setup_entry(hass: HomeAssistant, entry: ButtonPlusConfigEntry) -> bool:
    """Set up a Button+ device; an unreachable device is not a reason to retry, missing MQTT is."""
    if not await mqtt.async_wait_for_mqtt_client(hass):
        raise ConfigEntryNotReady("MQTT is not available")
    runtime = DeviceRuntime(hass, entry)
    await runtime.async_refresh()
    entry.runtime_data = runtime
    entry.async_on_unload(async_track_time_interval(hass, runtime.async_refresh, POLL_INTERVAL))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ButtonPlusConfigEntry) -> bool:
    """Unload a Button+ config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
