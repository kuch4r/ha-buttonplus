"""Entities the applied settings name but HA no longer has (removed or renamed) raise a repair issue."""

from dataclasses import replace

import pytest
from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.buttonplus.const import CONF_BROKER, CONF_CONNECTORS, CONF_FIRMWARE, DOMAIN
from custom_components.buttonplus.core.settings import (
    Condition,
    HomeSettings,
    Indicator,
    PressAction,
    Widget,
    default_settings,
)
from tests.common import load_device_config
from tests.fake_device import FakeDevice

BROKER = {"host": "192.0.2.62", "port": 1883, "username": "u", "password": "p"}
REFERENCE = load_device_config("reference_3.1.9-V2")


def _settings() -> dict:
    home = HomeSettings(
        widgets=(Widget("temp", "entity", 0, 0, 100, 3, "center", {"entity": "sensor.outdoor"}),),
        indicators=(
            Indicator(5, Condition("on", "light.hall"), action=PressAction("run", "script.morning")),
        ),
    )
    return replace(default_settings(), home=home).to_dict()


@pytest.fixture
async def device(socket_enabled):
    async with FakeDevice(REFERENCE) as fake:
        yield fake


@pytest.fixture
def present(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.outdoor", "4.5")
    hass.states.async_set("light.hall", "off")
    er.async_get(hass).async_get_or_create("script", "script", "morning", suggested_object_id="morning")


@pytest.fixture
async def entry(hass: HomeAssistant, hass_storage, mqtt_mock, device, present):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Kitchen",
        unique_id="btn_918274",
        data={
            "host": device.host,
            "macid": "btn_918274",
            "device_id": "btn_kitchen",
            CONF_CONNECTORS: REFERENCE["info"]["connectors"],
            CONF_FIRMWARE: "3.1.9-V2",
            CONF_BROKER: BROKER,
        },
    )
    entry.add_to_hass(hass)
    settings = _settings()
    hass_storage[f"buttonplus.settings.{entry.entry_id}"] = {
        "version": 1,
        "minor_version": 1,
        "key": f"buttonplus.settings.{entry.entry_id}",
        "data": {"draft": settings, "draft_generation": 1, "applied": settings, "applied_generation": 1},
    }
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    yield entry
    if hass.config_entries.async_get_entry(entry.entry_id):  # one test removes it
        await hass.config_entries.async_unload(entry.entry_id)


def _issue(hass: HomeAssistant, entry) -> ir.IssueEntry | None:
    return ir.async_get(hass).async_get_issue(DOMAIN, f"missing_entities_{entry.entry_id}")


async def test_no_issue_while_every_entity_exists(hass: HomeAssistant, entry) -> None:
    assert _issue(hass, entry) is None


async def test_a_removed_entity_raises_the_issue_until_it_returns(hass: HomeAssistant, entry) -> None:
    hass.states.async_remove("sensor.outdoor")
    await hass.async_block_till_done()
    issue = _issue(hass, entry)
    assert issue is not None
    assert not issue.is_fixable
    assert issue.translation_key == "missing_entities"
    assert issue.translation_placeholders == {"name": "Kitchen", "entities": "sensor.outdoor"}

    hass.states.async_set("sensor.outdoor", "5.0")
    await hass.async_block_till_done()
    assert _issue(hass, entry) is None


async def test_a_renamed_entity_raises_the_issue(hass: HomeAssistant, entry) -> None:
    er.async_get(hass).async_update_entity("script.morning", new_entity_id="script.wake_up")
    await hass.async_block_till_done()
    assert _issue(hass, entry).translation_placeholders["entities"] == "script.morning"


async def test_a_removed_registry_entry_raises_the_issue(hass: HomeAssistant, entry) -> None:
    er.async_get(hass).async_remove("script.morning")
    hass.states.async_remove("light.hall")
    await hass.async_block_till_done()
    assert _issue(hass, entry).translation_placeholders["entities"] == "light.hall, script.morning"


@pytest.mark.parametrize("present", [None])
async def test_entities_missing_at_startup_raise_the_issue(hass: HomeAssistant, entry) -> None:
    placeholders = _issue(hass, entry).translation_placeholders
    assert placeholders["entities"] == "light.hall, script.morning, sensor.outdoor"


async def test_removing_the_device_removes_the_issue(hass: HomeAssistant, entry) -> None:
    hass.states.async_remove("sensor.outdoor")
    await hass.async_block_till_done()
    assert _issue(hass, entry) is not None
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert _issue(hass, entry) is None


async def test_disabling_the_device_removes_the_issue(hass: HomeAssistant, entry) -> None:
    hass.states.async_remove("sensor.outdoor")
    await hass.async_block_till_done()
    assert _issue(hass, entry) is not None
    await hass.config_entries.async_set_disabled_by(entry.entry_id, ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    assert _issue(hass, entry) is None
