"""The Button+ panel is in the sidebar, admin-only, while at least one device is set up."""

from unittest.mock import patch

import pytest
from homeassistant.components.frontend import DATA_PANELS
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.buttonplus.const import CONF_BROKER, CONF_CONNECTORS, CONF_FIRMWARE, DOMAIN
from custom_components.buttonplus.device_client import CannotConnect
from tests.common import load_device_config

GET_CONFIG = "custom_components.buttonplus.runtime.DeviceClient.get_config"
FRONTEND_DIR = "custom_components.buttonplus.panel.FRONTEND_DIR"


@pytest.fixture(autouse=True)
def frontend(hass: HomeAssistant) -> None:
    hass.config.components.add("frontend")


def _entry(hass: HomeAssistant, macid: str) -> MockConfigEntry:
    config = load_device_config("reference_3.1.9-V2")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=macid,
        unique_id=macid,
        data={
            "host": "192.0.2.10",
            "macid": macid,
            "device_id": "btn_kitchen",
            CONF_CONNECTORS: config["info"]["connectors"],
            CONF_FIRMWARE: "3.1.8-V2",
            CONF_BROKER: {"host": "192.0.2.62", "port": 1883, "username": "u", "password": "p"},
        },
    )
    entry.add_to_hass(hass)
    return entry


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    with patch(GET_CONFIG, side_effect=CannotConnect("down")):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()


def _panel(hass: HomeAssistant):
    return hass.data.get(DATA_PANELS, {}).get(DOMAIN)


async def test_panel_comes_with_the_first_device_and_goes_with_the_last(
    hass: HomeAssistant, mqtt_mock, tmp_path
) -> None:
    (tmp_path / "buttonplus-panel.js").write_text("")
    first, second = _entry(hass, "btn_000001"), _entry(hass, "btn_000002")
    with patch(FRONTEND_DIR, tmp_path):
        await _setup(hass, first)  # sets up every entry of the integration
        assert second.state is ConfigEntryState.LOADED
        panel = _panel(hass)
        assert panel.require_admin
        assert panel.sidebar_title == "Button+"
        custom = panel.config["_panel_custom"]
        assert custom["name"] == "buttonplus-panel"
        assert custom["module_url"].startswith("/buttonplus_static/buttonplus-panel.js?v=")

        await hass.config_entries.async_unload(first.entry_id)
        assert _panel(hass) is not None
        await hass.config_entries.async_unload(second.entry_id)
        assert _panel(hass) is None

        await _setup(hass, first)
        assert _panel(hass) is not None


async def test_no_panel_without_a_built_bundle(hass: HomeAssistant, mqtt_mock, tmp_path) -> None:
    entry = _entry(hass, "btn_000001")
    with patch(FRONTEND_DIR, tmp_path):
        await _setup(hass, entry)
    assert _panel(hass) is None
