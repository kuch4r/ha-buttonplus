"""Setup: needs MQTT; a device that is offline still sets up from the layout cached in the entry."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.buttonplus.const import CONF_BROKER, CONF_CONNECTORS, CONF_FIRMWARE, DOMAIN
from custom_components.buttonplus.device_client import CannotConnect
from tests.common import load_device_config

GET_CONFIG = "custom_components.buttonplus.runtime.DeviceClient.get_config"
CONNECTIVITY = "binary_sensor.kitchen_connectivity"


@pytest.fixture
def mqtt_ready(mqtt_mock):
    return mqtt_mock


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    config = load_device_config("reference_3.1.9-V2")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Kitchen",
        unique_id="btn_918274",
        data={
            "host": "192.0.2.10",
            "macid": "btn_918274",
            "device_id": "btn_kitchen",
            CONF_CONNECTORS: config["info"]["connectors"],
            CONF_FIRMWARE: "3.1.8-V2",
            CONF_BROKER: {"host": "192.0.2.62", "port": 1883, "username": "u", "password": "p"},
        },
    )
    entry.add_to_hass(hass)
    return entry


async def _setup(hass: HomeAssistant, entry: MockConfigEntry, **patch_kwargs) -> None:
    with patch(GET_CONFIG, **patch_kwargs):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()


async def test_without_mqtt_setup_is_retried(hass: HomeAssistant, entry) -> None:
    await _setup(hass, entry, return_value=load_device_config("reference_3.1.9-V2"))
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_online_device(hass: HomeAssistant, mqtt_ready, entry, device_registry) -> None:
    await _setup(hass, entry, return_value=load_device_config("reference_3.1.9-V2"))
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(CONNECTIVITY).state == STATE_ON
    device = device_registry.async_get_device_by_identifier((DOMAIN, "btn_918274"), entry.entry_id)
    assert device.name == "Kitchen"
    assert device.sw_version == "3.1.9-V2"
    assert entry.data[CONF_FIRMWARE] == "3.1.9-V2"


async def test_offline_device_sets_up_from_cached_layout(hass: HomeAssistant, mqtt_ready, entry) -> None:
    await _setup(hass, entry, side_effect=CannotConnect("down"))
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(CONNECTIVITY).state == STATE_OFF
    assert [m.connector for m in entry.runtime_data.layout.modules] == [1, 2, 3, 4]


async def test_other_device_at_the_address_is_not_ours(hass: HomeAssistant, mqtt_ready, entry) -> None:
    other = load_device_config("reference_3.1.9-V2")
    other["info"].update(macid="btn_000002", firmware="9.9.9-V2")
    await _setup(hass, entry, return_value=other)
    assert hass.states.get(CONNECTIVITY).state == STATE_OFF
    assert entry.data[CONF_FIRMWARE] == "3.1.8-V2"


async def test_device_coming_online_is_noticed(hass: HomeAssistant, mqtt_ready, entry) -> None:
    await _setup(hass, entry, side_effect=CannotConnect("down"))
    with patch(GET_CONFIG, return_value=load_device_config("reference_3.1.9-V2")):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=2))
        await hass.async_block_till_done()
    assert hass.states.get(CONNECTIVITY).state == STATE_ON


async def test_unload(hass: HomeAssistant, mqtt_ready, entry) -> None:
    await _setup(hass, entry, return_value=load_device_config("reference_3.1.9-V2"))
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
