"""Diagnostics: entry data and the device's current config, with broker and Wi-Fi secrets redacted."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from . import ButtonPlusConfigEntry
from .const import CONF_MACID
from .store import BackupStore

TO_REDACT = {CONF_PASSWORD, CONF_USERNAME, "ssid", "mac", "wifipassword"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ButtonPlusConfigEntry
) -> dict[str, Any]:
    runtime = entry.runtime_data
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "online": runtime.online,
        "device_config": async_redact_data(runtime.config, TO_REDACT) if runtime.config else None,
        "backup_stored": await BackupStore(hass, entry.data[CONF_MACID]).async_load() is not None,
    }
