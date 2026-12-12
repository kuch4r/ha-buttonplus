"""Config flow for Button+."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import DOMAIN


class ButtonPlusConfigFlow(ConfigFlow, domain=DOMAIN):
    """Onboard a Button+ device."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Manual onboarding arrives in plan step 1.6."""
        return self.async_abort(reason="not_implemented")
