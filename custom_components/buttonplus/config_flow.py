"""Config flow for Button+."""

from __future__ import annotations

import asyncio
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import CONF_BROKER, CONF_CONNECTORS, CONF_DEVICE_ID, CONF_FIRMWARE, CONF_MACID, DOMAIN
from .core.broker import broker_host, device_broker, unreachable_from_device
from .core.layout import Layout, LayoutError, ModuleType, UnknownModuleError, parse_layout
from .device_client import CannotConnect, DeviceClient, DeviceError, InvalidResponse, NotButtonPlus
from .discovery import async_scan_network
from .store import BackupError, BackupStore

MODULE_NAMES = {ModuleType.DISPLAY: "display", ModuleType.BAR: "button bar"}


def describe_layout(layout: Layout) -> str:
    parts = [f"{m.connector}: {MODULE_NAMES[m.type]}" for m in layout.modules if m.type in MODULE_NAMES]
    return "Connector " + ", ".join(parts) if parts else "No modules"


class ButtonPlusConfigFlow(ConfigFlow, domain=DOMAIN):
    """Onboard a Button+ device."""

    VERSION = 1

    def __init__(self) -> None:
        self._host = ""
        self._config: dict[str, Any] = {}
        self._layout: Layout | None = None
        self._name = ""
        self._scan_task: asyncio.Task[dict[str, dict[str, Any]]] | None = None
        self._found: dict[str, dict[str, Any]] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Scan the local network or enter the address by hand."""
        return self.async_show_menu(step_id="user", menu_options=["scan", "manual"])

    async def async_step_manual(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Manual host or IP address."""
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        # After the scan, HA passes the scan step's input on to this step.
        if user_input is not None and CONF_HOST in user_input:
            host = user_input[CONF_HOST].strip()
            client = DeviceClient(async_get_clientsession(self.hass), host)
            try:
                config = await client.get_config()
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except NotButtonPlus:
                errors["base"] = "not_buttonplus"
            except InvalidResponse:
                errors["base"] = "invalid_response"
            else:
                if (result := await self._async_accept(host, config, errors, placeholders)) is not None:
                    return result
        return self.async_show_form(
            step_id="manual",
            data_schema=vol.Schema({vol.Required(CONF_HOST): str}),
            errors=errors,
            description_placeholders=placeholders or None,
        )

    async def async_step_scan(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask every address of HA's local networks for /config."""
        if self._scan_task is None:
            self._scan_task = self.hass.async_create_task(async_scan_network(self.hass))
        if not self._scan_task.done():
            return self.async_show_progress(
                step_id="scan", progress_action="scan", progress_task=self._scan_task
            )
        self._found = self._scan_task.result()
        return self.async_show_progress_done(next_step_id="pick")

    async def async_step_pick(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose one of the devices the scan found that is not set up yet."""
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        # After the scan, HA passes the scan step's input on to this step.
        if user_input is not None and CONF_HOST in user_input:
            host = user_input[CONF_HOST]
            if (
                result := await self._async_accept(host, self._found[host], errors, placeholders)
            ) is not None:
                return result
        configured = {entry.unique_id: entry for entry in self._async_current_entries(include_ignore=False)}
        choices: dict[str, str] = {}
        for host, config in self._found.items():
            info = config["info"]
            entry = configured.get(info["macid"])
            if entry is None:
                choices[host] = f"{_default_name(config)} ({host}, {info.get('firmware', '')})"
            elif entry.data.get(CONF_HOST) != host and not await self._async_still_at(entry):
                self.hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_HOST: host})
                if entry.state is ConfigEntryState.LOADED:
                    self.hass.config_entries.async_schedule_reload(entry.entry_id)
        if not choices:
            return self.async_abort(reason="no_devices_found")
        return self.async_show_form(
            step_id="pick",
            data_schema=vol.Schema({vol.Required(CONF_HOST): vol.In(choices)}),
            errors=errors,
            description_placeholders=placeholders or None,
        )

    async def _async_still_at(self, entry: ConfigEntry) -> bool:
        """Whether the device still answers at its saved address; then another responder claiming
        its id must not take over the address, and with it the config and broker credentials."""
        client = DeviceClient(async_get_clientsession(self.hass), entry.data[CONF_HOST])
        try:
            config = await client.get_config()
        except DeviceError:
            return False
        return config["info"].get("macid") == entry.unique_id

    async def _async_accept(
        self, host: str, config: dict[str, Any], errors: dict[str, str], placeholders: dict[str, str]
    ) -> ConfigFlowResult | None:
        """A Button+ answered at host: continue with it, or fill errors and return None."""
        try:
            layout = parse_layout(config["info"])
        except UnknownModuleError as err:
            errors["base"] = "unknown_module"
            placeholders.update(connector=str(err.connector), type_code=str(err.type_code))
            return None
        except LayoutError:
            errors["base"] = "invalid_response"
            return None
        await self.async_set_unique_id(config["info"]["macid"])
        self._abort_if_unique_id_configured(updates={CONF_HOST: host})
        self._host, self._config, self._layout = host, config, layout
        return await self.async_step_name()

    async def async_step_name(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Confirm the detected device and give it a name."""
        info = self._config["info"]
        if user_input is not None:
            self._name = user_input[CONF_NAME]
            return await self.async_step_broker()
        assert self._layout is not None
        default_name = _default_name(self._config)
        return self.async_show_form(
            step_id="name",
            data_schema=vol.Schema({vol.Required(CONF_NAME, default=default_name): str}),
            description_placeholders={
                "device_id": info.get("id", ""),
                "firmware": info.get("firmware", ""),
                "layout": describe_layout(self._layout),
            },
        )

    async def async_step_broker(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The broker address as the device must reach it (HA's own address may be internal)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = broker_host(user_input[CONF_HOST])
            if host is None:
                errors[CONF_HOST] = "invalid_host"
            elif unreachable_from_device(host):
                errors[CONF_HOST] = "unreachable_from_device"
            else:
                user_input = {**user_input, CONF_HOST: host}
                info = self._config["info"]
                broker = {
                    CONF_HOST: host,
                    CONF_PORT: user_input[CONF_PORT],
                    CONF_USERNAME: user_input.get(CONF_USERNAME, ""),
                    CONF_PASSWORD: user_input.get(CONF_PASSWORD) or self._known_password(user_input),
                }
                try:
                    await BackupStore(self.hass, info["macid"]).async_save_original(self._config)
                except BackupError:
                    errors["base"] = "backup_failed"
                else:
                    return self.async_create_entry(
                        title=self._name,
                        data={
                            CONF_HOST: self._host,
                            CONF_MACID: info["macid"],
                            CONF_DEVICE_ID: info.get("id", ""),
                            CONF_CONNECTORS: info["connectors"],
                            CONF_FIRMWARE: info.get("firmware", ""),
                            CONF_BROKER: broker,
                        },
                    )
        prefill = self._broker_prefill()
        host_key = (
            vol.Required(CONF_HOST, default=prefill[CONF_HOST])
            if prefill.get(CONF_HOST)
            else vol.Required(CONF_HOST)
        )
        schema = vol.Schema(
            {
                host_key: str,
                vol.Required(CONF_PORT, default=prefill.get(CONF_PORT) or 1883): vol.All(
                    int, vol.Range(min=1, max=65535)
                ),
                vol.Optional(CONF_USERNAME, default=prefill.get(CONF_USERNAME) or ""): str,
                vol.Optional(CONF_PASSWORD): str,
            }
        )
        return self.async_show_form(step_id="broker", data_schema=schema, errors=errors)

    def _broker_prefill(self) -> dict[str, Any]:
        """The device's current broker if it has one, else HA's MQTT broker. Passwords are never prefilled."""
        current = device_broker(self._config)
        if current is None:
            ha = next(iter(self.hass.config_entries.async_entries("mqtt")), None)
            data = ha.data if ha else {}
            current = {
                CONF_HOST: data.get("broker", ""),
                CONF_PORT: data.get(CONF_PORT),
                CONF_USERNAME: data.get(CONF_USERNAME),
            }
        if unreachable_from_device(current.get(CONF_HOST) or ""):
            current = {**current, CONF_HOST: ""}
        return current

    def _known_password(self, user_input: dict[str, Any]) -> str:
        """An empty password field keeps the known one for the same account on the same broker."""
        known = device_broker(self._config) or {}
        same_account = known.get(CONF_USERNAME) == user_input.get(CONF_USERNAME, "")
        same_broker = known.get(CONF_HOST) == user_input[CONF_HOST]
        if same_account and same_broker:
            return known.get(CONF_PASSWORD) or ""
        ha = next(iter(self.hass.config_entries.async_entries("mqtt")), None)
        if ha and ha.data.get(CONF_USERNAME) == user_input.get(CONF_USERNAME, ""):
            return ha.data.get(CONF_PASSWORD) or ""
        return ""


def _default_name(config: dict[str, Any]) -> str:
    """The device's location, else its id; the config comes from the device, so check the types."""
    core = config.get("core")
    for name in ((core if isinstance(core, dict) else {}).get("location"), config["info"].get("id")):
        if isinstance(name, str) and name:
            return name
    return "Button+"
