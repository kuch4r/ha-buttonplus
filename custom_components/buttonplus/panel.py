"""The Button+ sidebar panel: present, admin-only, while at least one device is set up."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components.frontend import (
    async_panel_exists,
    async_register_built_in_panel,
    async_remove_panel,
)
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

PANEL_URL = DOMAIN
STATIC_URL = f"/{DOMAIN}_static"
FRONTEND_DIR = Path(__file__).parent / "frontend"  # built by the release workflow
BUNDLE = "buttonplus-panel.js"
ELEMENT = "buttonplus-panel"
_STATIC_REGISTERED = f"{DOMAIN}_static_registered"


async def async_add_panel(hass: HomeAssistant) -> None:
    if "frontend" not in hass.config.components or async_panel_exists(hass, PANEL_URL):
        return
    bundle = FRONTEND_DIR / BUNDLE
    try:
        version = int((await hass.async_add_executor_job(bundle.stat)).st_mtime)
    except FileNotFoundError:
        _LOGGER.warning("Panel bundle missing, no Button+ panel: %s", bundle)
        return
    if not hass.data.get(_STATIC_REGISTERED):  # a static path cannot be removed again
        hass.data[_STATIC_REGISTERED] = True
        # Cacheable: the module URL is versioned.
        await hass.http.async_register_static_paths([StaticPathConfig(STATIC_URL, str(FRONTEND_DIR), True)])
    if async_panel_exists(hass, PANEL_URL):  # another device set up meanwhile
        return
    async_register_built_in_panel(
        hass,
        "custom",
        sidebar_title="Button+",
        sidebar_icon="mdi:gesture-tap-button",
        frontend_url_path=PANEL_URL,
        config={
            "_panel_custom": {
                "name": ELEMENT,
                "module_url": f"{STATIC_URL}/{BUNDLE}?v={version}",
                "embed_iframe": False,
                "trust_external": False,
            }
        },
        require_admin=True,
    )


@callback
def async_remove_panel_if_last(hass: HomeAssistant, entry: ConfigEntry) -> None:
    others = [
        other
        for other in hass.config_entries.async_entries(DOMAIN)
        if other.entry_id != entry.entry_id and other.state is ConfigEntryState.LOADED
    ]
    if not others:
        async_remove_panel(hass, PANEL_URL, warn_if_unknown=False)
