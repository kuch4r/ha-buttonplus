"""Onboarding: manual host or scan -> detected device -> name -> broker -> entry keyed by macid."""

import asyncio
from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.buttonplus.const import (
    CONF_BROKER,
    CONF_CONNECTORS,
    CONF_DEVICE_ID,
    CONF_FIRMWARE,
    CONF_MACID,
    DOMAIN,
)
from custom_components.buttonplus.device_client import CannotConnect, InvalidResponse, NotButtonPlus
from custom_components.buttonplus.store import BackupError, BackupStore
from tests.common import load_device_config

HOST = "192.0.2.10"
BROKER = {"host": "192.0.2.62", "port": 1883, "username": "mqtt_user", "password": "pw"}
GET_CONFIG = "custom_components.buttonplus.config_flow.DeviceClient.get_config"


async def _start(hass: HomeAssistant, host: str = HOST, **patch_kwargs):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "manual"})
    assert result["step_id"] == "manual"
    with patch(GET_CONFIG, **patch_kwargs):
        return await hass.config_entries.flow.async_configure(result["flow_id"], {"host": host})


async def test_manual_host_creates_entry(hass: HomeAssistant) -> None:
    result = await _start(hass, return_value=load_device_config("reference_3.1.9-V2"))
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "name"
    assert (
        result["description_placeholders"]["layout"] == "Connector 2: display, 3: button bar, 4: button bar"
    )
    assert result["description_placeholders"]["firmware"] == "3.1.9-V2"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"name": "Kitchen"})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "broker"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], BROKER)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Kitchen"
    assert await BackupStore(hass, "btn_918274").async_load() == load_device_config("reference_3.1.9-V2")
    assert result["data"] == {
        "host": HOST,
        CONF_MACID: "btn_918274",
        CONF_DEVICE_ID: "btn_kitchen",
        CONF_CONNECTORS: load_device_config("reference_3.1.9-V2")["info"]["connectors"],
        CONF_FIRMWARE: "3.1.9-V2",
        CONF_BROKER: BROKER,
    }
    assert result["result"].unique_id == "btn_918274"


async def test_name_defaults_to_device_location(hass: HomeAssistant) -> None:
    result = await _start(hass, return_value=load_device_config("reference_3.1.9-V2"))
    defaults = {str(key): key.default() for key in result["data_schema"].schema}
    assert defaults["name"] == "Kitchen"


@pytest.mark.parametrize(
    ("exc", "error"),
    [
        (CannotConnect("x"), "cannot_connect"),
        (NotButtonPlus("x"), "not_buttonplus"),
        (InvalidResponse("x"), "invalid_response"),
    ],
)
async def test_device_errors_reshow_form(hass: HomeAssistant, exc, error) -> None:
    result = await _start(hass, side_effect=exc)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "manual"
    assert result["errors"] == {"base": error}


async def test_unknown_module_is_refused(hass: HomeAssistant) -> None:
    config = load_device_config("reference_3.1.9-V2")
    config["info"]["connectors"][3]["type"] = 9
    result = await _start(hass, return_value=config)
    assert result["errors"] == {"base": "unknown_module"}
    assert result["description_placeholders"] == {"connector": "4", "type_code": "9"}


async def test_already_configured_updates_host(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id="btn_918274", data={"host": "192.0.2.99"})
    entry.add_to_hass(hass)
    result = await _start(hass, return_value=load_device_config("reference_3.1.9-V2"))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data["host"] == HOST


@pytest.mark.parametrize(
    "core", [None, "x", {"location": ["Kitchen"]}], ids=["null", "string", "location-list"]
)
async def test_malformed_core_section_still_shows_name_form(hass: HomeAssistant, core) -> None:
    config = load_device_config("reference_3.1.9-V2")
    config["core"] = core
    result = await _start(hass, return_value=config)
    assert result["step_id"] == "name"
    assert _name_default(result) == "btn_kitchen"


async def test_failed_backup_creates_no_entry(hass: HomeAssistant) -> None:
    result = await _at_broker_step(hass, load_device_config("reference_3.1.9-V2"))
    with patch(
        "custom_components.buttonplus.config_flow.BackupStore.async_save_original", side_effect=BackupError
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], BROKER)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "backup_failed"}
    assert not hass.config_entries.async_entries(DOMAIN)


def _name_default(result) -> str:
    return {str(key): key.default() for key in result["data_schema"].schema}["name"]


async def _at_broker_step(hass: HomeAssistant, config: dict):
    result = await _start(hass, return_value=config)
    return await hass.config_entries.flow.async_configure(result["flow_id"], {"name": "Kitchen"})


def _defaults(result) -> dict:
    return {str(key): key.default() for key in result["data_schema"].schema if callable(key.default)}


async def test_broker_prefilled_from_device(hass: HomeAssistant) -> None:
    result = await _at_broker_step(hass, load_device_config("reference_3.1.9-V2"))
    assert _defaults(result) == {"host": "192.0.2.62", "port": 1883, "username": "REDACTED"}


@pytest.fixture
def mqtt_not_started():
    """Only the MQTT entry's data matters here; do not let the mqtt integration connect."""
    with patch("homeassistant.components.mqtt.async_setup_entry", return_value=True):
        yield


@pytest.mark.usefixtures("mqtt_not_started")
async def test_broker_prefilled_from_ha_mqtt_when_device_has_none(hass: HomeAssistant) -> None:
    MockConfigEntry(
        domain="mqtt", data={"broker": "192.0.2.70", "port": 1884, "username": "ha", "password": "x"}
    ).add_to_hass(hass)
    config = load_device_config("reference_3.1.9-V2")
    config["brokers"] = []
    result = await _at_broker_step(hass, config)
    assert _defaults(result) == {"host": "192.0.2.70", "port": 1884, "username": "ha"}


@pytest.mark.usefixtures("mqtt_not_started")
async def test_ha_internal_broker_name_is_not_prefilled(hass: HomeAssistant) -> None:
    MockConfigEntry(domain="mqtt", data={"broker": "core-mosquitto", "port": 1883}).add_to_hass(hass)
    config = load_device_config("reference_3.1.9-V2")
    config["brokers"] = []
    result = await _at_broker_step(hass, config)
    assert "host" not in _defaults(result)


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "core-mosquitto"])
async def test_broker_unreachable_from_device_is_rejected(hass: HomeAssistant, host: str) -> None:
    result = await _at_broker_step(hass, load_device_config("reference_3.1.9-V2"))
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {**BROKER, "host": host})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"host": "unreachable_from_device"}


async def test_empty_password_keeps_the_devices_password(hass: HomeAssistant) -> None:
    config = load_device_config("reference_3.1.9-V2")
    config["brokers"][0].update(username="mqtt_user", password="device-pw")
    result = await _at_broker_step(hass, config)
    no_password = {k: v for k, v in BROKER.items() if k != "password"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], no_password)
    assert result["data"][CONF_BROKER]["password"] == "device-pw"


async def test_empty_password_for_another_account_stays_empty(hass: HomeAssistant) -> None:
    config = load_device_config("reference_3.1.9-V2")
    config["brokers"][0].update(username="mqtt_user", password="device-pw")
    result = await _at_broker_step(hass, config)
    other = {"host": "192.0.2.62", "port": 1883, "username": "someone_else"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], other)
    assert result["data"][CONF_BROKER]["password"] == ""


async def test_pasted_broker_url_is_stored_as_host(hass: HomeAssistant) -> None:
    result = await _at_broker_step(hass, load_device_config("reference_3.1.9-V2"))
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**BROKER, "host": "mqtt://192.0.2.62:1883/"}
    )
    assert result["data"][CONF_BROKER]["host"] == "192.0.2.62"


async def test_broker_host_that_is_not_a_host_is_rejected(hass: HomeAssistant) -> None:
    result = await _at_broker_step(hass, load_device_config("reference_3.1.9-V2"))
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**BROKER, "host": "my broker"}
    )
    assert result["errors"] == {"host": "invalid_host"}


@pytest.mark.parametrize("port", [0, 65536])
async def test_broker_port_out_of_range_is_rejected(hass: HomeAssistant, port: int) -> None:
    result = await _at_broker_step(hass, load_device_config("reference_3.1.9-V2"))
    with pytest.raises(InvalidData):
        await hass.config_entries.flow.async_configure(result["flow_id"], {**BROKER, "port": port})


SCAN = "custom_components.buttonplus.config_flow.async_scan_network"


async def _scan(hass: HomeAssistant, found: dict):
    scanned = asyncio.Event()

    async def scan(_hass: HomeAssistant) -> dict:
        await scanned.wait()
        return found

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    with patch(SCAN, side_effect=scan):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "scan"})
        assert result["type"] is FlowResultType.SHOW_PROGRESS
        scanned.set()
        await hass.async_block_till_done()
    return await hass.config_entries.flow.async_configure(result["flow_id"])


def _other_device() -> dict:
    config = load_device_config("reference_3.1.9-V2")
    config["info"].update(macid="btn_000002", id="btn_hall")
    config["core"]["location"] = "Hall"
    return config


def _two_devices() -> dict:
    return {HOST: load_device_config("reference_3.1.9-V2"), "192.0.2.11": _other_device()}


async def test_scan_lists_found_devices_and_continues_with_the_picked_one(hass: HomeAssistant) -> None:
    result = await _scan(
        hass, {HOST: load_device_config("reference_3.1.9-V2"), "192.0.2.11": _other_device()}
    )
    assert result["step_id"] == "pick"
    choices = result["data_schema"].schema["host"].container
    assert choices == {HOST: "Kitchen (192.0.2.10, 3.1.9-V2)", "192.0.2.11": "Hall (192.0.2.11, 3.1.9-V2)"}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": "192.0.2.11"})
    assert result["step_id"] == "name"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"name": "Hall"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], BROKER)
    assert result["data"]["host"] == "192.0.2.11"
    assert result["result"].unique_id == "btn_000002"


async def test_scan_hides_configured_devices_and_updates_their_host(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id="btn_918274", data={"host": "192.0.2.99"})
    entry.add_to_hass(hass)
    with patch(GET_CONFIG, side_effect=CannotConnect):
        result = await _scan(
            hass, {HOST: load_device_config("reference_3.1.9-V2"), "192.0.2.11": _other_device()}
        )
    assert list(result["data_schema"].schema["host"].container) == ["192.0.2.11"]
    assert entry.data["host"] == HOST


async def test_scan_reloads_a_loaded_entry_whose_host_changed(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="btn_918274", data={"host": "192.0.2.99"}, state=ConfigEntryState.LOADED
    )
    entry.add_to_hass(hass)
    with (
        patch.object(hass.config_entries, "async_schedule_reload") as reload,
        patch(GET_CONFIG, side_effect=CannotConnect),
    ):
        await _scan(hass, {HOST: load_device_config("reference_3.1.9-V2"), "192.0.2.11": _other_device()})
    reload.assert_called_once_with(entry.entry_id)


async def test_scan_keeps_the_host_while_the_device_still_answers_there(hass: HomeAssistant) -> None:
    """Another responder claiming the device's id must not take over its address (and credentials)."""
    entry = MockConfigEntry(domain=DOMAIN, unique_id="btn_918274", data={"host": "192.0.2.99"})
    entry.add_to_hass(hass)
    with patch(GET_CONFIG, return_value=load_device_config("reference_3.1.9-V2")) as get_config:
        await _scan(hass, {HOST: load_device_config("reference_3.1.9-V2"), "192.0.2.11": _other_device()})
    get_config.assert_awaited_once()
    assert entry.data["host"] == "192.0.2.99"


async def test_scan_lists_device_with_malformed_core(hass: HomeAssistant) -> None:
    other = _other_device()
    other["core"] = "x"
    result = await _scan(hass, {HOST: load_device_config("reference_3.1.9-V2"), "192.0.2.11": other})
    assert result["data_schema"].schema["host"].container["192.0.2.11"] == "btn_hall (192.0.2.11, 3.1.9-V2)"


async def test_scan_without_new_devices_aborts(hass: HomeAssistant) -> None:
    MockConfigEntry(domain=DOMAIN, unique_id="btn_918274", data={"host": HOST}).add_to_hass(hass)
    result = await _scan(hass, {HOST: load_device_config("reference_3.1.9-V2")})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_devices_found"


async def test_picked_device_with_unknown_module_shows_error(hass: HomeAssistant) -> None:
    config = load_device_config("reference_3.1.9-V2")
    config["info"]["connectors"][0]["type"] = 9
    result = await _scan(hass, {HOST: config})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST})
    assert result["step_id"] == "pick"
    assert result["errors"] == {"base": "unknown_module"}
    assert result["description_placeholders"] == {"connector": "1", "type_code": "9"}
