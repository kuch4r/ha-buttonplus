"""Config flow for Button+."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import CONF_DEVICE_ID, CONF_MACID, DOMAIN
from .core.layout import Layout, LayoutError, ModuleType, UnknownModuleError, parse_layout
from .device_client import CannotConnect, DeviceClient, InvalidResponse, NotButtonPlus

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

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Manual host or IP address."""
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            client = DeviceClient(async_get_clientsession(self.hass), host)
            try:
                config = await client.get_config()
                layout = parse_layout(config["info"])
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except NotButtonPlus:
                errors["base"] = "not_buttonplus"
            except UnknownModuleError as err:
                errors["base"] = "unknown_module"
                placeholders = {"connector": str(err.connector), "type_code": str(err.type_code)}
            except (InvalidResponse, LayoutError):
                errors["base"] = "invalid_response"
            else:
                await self.async_set_unique_id(config["info"]["macid"])
                self._abort_if_unique_id_configured(updates={CONF_HOST: host})
                self._host, self._config, self._layout = host, config, layout
                return await self.async_step_name()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_HOST): str}),
            errors=errors,
            description_placeholders=placeholders or None,
        )

    async def async_step_name(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Confirm the detected device and give it a name."""
        info = self._config["info"]
        if user_input is not None:
            return self.async_create_entry(
                title=user_input[CONF_NAME],
                data={CONF_HOST: self._host, CONF_MACID: info["macid"], CONF_DEVICE_ID: info.get("id", "")},
            )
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


def _default_name(config: dict[str, Any]) -> str:
    """The device's location, else its id; the config comes from the device, so check the types."""
    core = config.get("core")
    for name in ((core if isinstance(core, dict) else {}).get("location"), config["info"].get("id")):
        if isinstance(name, str) and name:
            return name
    return "Button+"
