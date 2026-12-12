"""Websocket commands for the Button+ panel. Every command is admin-only."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_HOST
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_track_point_in_time
from homeassistant.util import dt as dt_util

from .const import CONF_CONNECTORS, CONF_MACID, DOMAIN
from .core.compiler import validate
from .core.errors import SettingsError
from .core.inputs import template_problems
from .core.preview import page_model
from .core.settings import DeviceSettings
from .runtime import DeviceRuntime
from .runtime.applier import ApplyError

_ENTRY = {vol.Required("entry_id"): str}


@callback
def async_register(hass: HomeAssistant) -> None:
    for command in (ws_devices, ws_status, ws_get, ws_validate, ws_apply, ws_preview):
        websocket_api.async_register_command(hass, command)


def _runtime(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> DeviceRuntime | None:
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "No such Button+ device")
        return None
    return entry.runtime_data


def _settings(connection: websocket_api.ActiveConnection, msg: dict) -> DeviceSettings | None:
    try:
        return DeviceSettings.from_dict(msg["settings"])
    except SettingsError as err:
        connection.send_error(msg["id"], "invalid_settings", str(err))
        return None


def _problems(runtime: DeviceRuntime, settings: DeviceSettings) -> list[dict[str, Any]]:
    return [asdict(problem) for problem in validate(settings, runtime.layout)]


def _device(entry: ConfigEntry) -> dict[str, Any]:
    runtime: DeviceRuntime = entry.runtime_data
    return {
        "entry_id": entry.entry_id,
        "title": entry.title,
        "macid": entry.data[CONF_MACID],
        "host": entry.data[CONF_HOST],
        "firmware": runtime.firmware,
        "online": runtime.online,
        "connectors": entry.data[CONF_CONNECTORS],
    }


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "buttonplus/devices"})
@callback
def ws_devices(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    connection.send_result(msg["id"], [_device(entry) for entry in entries])


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "buttonplus/device/status", **_ENTRY})
@callback
def ws_status(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    if (runtime := _runtime(hass, connection, msg)) is None:
        return
    assert runtime.display is not None
    connection.send_result(
        msg["id"],
        {
            "state": runtime.display.state.machine.state,
            "online": runtime.online,
            "revision": runtime.store.draft_generation,
            "applied_revision": runtime.store.applied_generation,
            "problems": _problems(runtime, runtime.store.draft),
            "warnings": [asdict(p) for p in template_problems(runtime.display.inputs)],
        },
    )


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "buttonplus/settings/get", **_ENTRY})
@callback
def ws_get(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    if (runtime := _runtime(hass, connection, msg)) is None:
        return
    store = runtime.store
    connection.send_result(msg["id"], {"settings": store.draft.to_dict(), "revision": store.draft_generation})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "buttonplus/settings/validate", **_ENTRY, vol.Required("settings"): dict}
)
@callback
def ws_validate(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    if (runtime := _runtime(hass, connection, msg)) is None:
        return
    if (settings := _settings(connection, msg)) is None:
        return
    connection.send_result(msg["id"], {"problems": _problems(runtime, settings)})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "buttonplus/settings/apply",
        **_ENTRY,
        vol.Required("settings"): dict,
        vol.Required("revision"): int,
    }
)
@websocket_api.async_response
async def ws_apply(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Save the settings as the new draft and push them; `revision` is the draft they were edited from."""
    if (runtime := _runtime(hass, connection, msg)) is None:
        return
    if msg["revision"] != runtime.store.draft_generation:
        connection.send_error(msg["id"], "stale_revision", "The settings were changed elsewhere; reload them")
        return
    if (settings := _settings(connection, msg)) is None:
        return
    if problems := _problems(runtime, settings):
        connection.send_error(msg["id"], "invalid_settings", f"Settings have problems: {problems}")
        return
    revision = await runtime.store.async_save_draft(settings)
    assert runtime.applier is not None
    try:
        await runtime.applier.async_apply()
    except ApplyError as err:
        # The draft is saved; its revision lets the panel retry without a stale_revision.
        connection.send_error(
            msg["id"],
            "apply_failed",
            str(err),
            translation_key="apply_failed",
            translation_domain=DOMAIN,
            translation_placeholders={"error": str(err), "revision": revision},
        )
        return
    connection.send_result(msg["id"], {"revision": revision})


def unloaded_signal(entry_id: str) -> str:
    """Dispatcher signal sent when an entry unloads, ending its open previews."""
    return f"{DOMAIN}_unloaded_{entry_id}"


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "buttonplus/preview/subscribe", **_ENTRY})
@callback
def ws_preview(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Push the draft's page model now, on draft saves, entity changes and clock ticks."""
    if (runtime := _runtime(hass, connection, msg)) is None:
        return
    timer: CALLBACK_TYPE | None = None

    @callback
    def send(_now: datetime | None = None) -> None:
        nonlocal timer
        if timer:
            timer()
            timer = None
        model, wakeup = page_model(
            runtime.store.draft,
            runtime.layout,
            dt_util.now(),
            runtime.display.inputs if runtime.display else None,
            runtime.display.notices if runtime.display else None,
        )
        connection.send_message(websocket_api.event_message(msg["id"], model))
        if wakeup is not None:
            timer = async_track_point_in_time(hass, send, wakeup)

    remove_listener = runtime.store.add_listener(send)
    remove_inputs = runtime.display.add_inputs_listener(send) if runtime.display else lambda: None

    @callback
    def unsubscribe() -> None:
        remove_listener()
        remove_inputs()
        remove_unload()
        if timer:
            timer()

    @callback
    def unloaded() -> None:
        """A reload brings a new store; the panel subscribes again to follow it."""
        connection.subscriptions.pop(msg["id"])()
        connection.send_error(msg["id"], "unloaded", "The device was unloaded")

    remove_unload = async_dispatcher_connect(hass, unloaded_signal(msg["entry_id"]), unloaded)

    connection.subscriptions[msg["id"]] = unsubscribe
    connection.send_result(msg["id"])
    send()
