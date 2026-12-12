"""Drift raises a fixable repair that pushes again; after "Restore backup" the device is left alone."""

from datetime import timedelta
from http import HTTPStatus

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_mqtt_message,
    async_fire_time_changed,
)

from custom_components.buttonplus.const import CONF_BROKER, CONF_CONNECTORS, CONF_FIRMWARE, DOMAIN
from custom_components.buttonplus.core.apply_state import State
from custom_components.buttonplus.core.compiler import compile_config
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.settings import default_settings
from custom_components.buttonplus.store import BackupStore
from tests.common import load_device_config
from tests.fake_device import FakeDevice

BROKER = {"host": "192.0.2.62", "port": 1883, "username": "u", "password": "p"}
REFERENCE = load_device_config("reference_3.1.9-V2")
SENSOR = "buttonplus/btn_kitchen/sensor/sens1"


def _applied_config() -> dict:
    compiled = compile_config(default_settings(), parse_layout(REFERENCE["info"]), REFERENCE, BROKER)
    return {"info": REFERENCE["info"], **compiled}


@pytest.fixture
async def device(socket_enabled):
    async with FakeDevice(REFERENCE) as fake:
        yield fake


@pytest.fixture
def applied(hass_storage) -> bool:
    return True


@pytest.fixture
async def entry(hass: HomeAssistant, hass_storage, mqtt_mock, device, applied):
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
    settings = default_settings().to_dict()
    hass_storage[f"buttonplus.settings.{entry.entry_id}"] = {
        "version": 1,
        "minor_version": 1,
        "key": f"buttonplus.settings.{entry.entry_id}",
        "data": {
            "draft": settings,
            "draft_generation": 1,
            "applied": settings if applied else None,
            "applied_generation": 1 if applied else None,
        },
    }
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    yield entry
    await hass.config_entries.async_unload(entry.entry_id)


def _issue(hass: HomeAssistant, entry) -> ir.IssueEntry | None:
    return ir.async_get(hass).async_get_issue(DOMAIN, f"drift_{entry.entry_id}")


async def _refresh(hass: HomeAssistant) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=1))
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_drift_raises_a_fixable_issue(hass: HomeAssistant, entry) -> None:
    issue = _issue(hass, entry)
    assert issue is not None
    assert issue.is_fixable


@pytest.mark.parametrize("applied", [False])
async def test_no_issue_before_anything_was_applied(hass: HomeAssistant, entry) -> None:
    assert _issue(hass, entry) is None


async def test_issue_goes_when_the_device_matches_again(hass: HomeAssistant, entry, device) -> None:
    device.config = _applied_config()
    await _refresh(hass)
    assert _issue(hass, entry) is None


async def _fix(hass: HomeAssistant, hass_client, entry) -> dict:
    assert await async_setup_component(hass, "repairs", {})
    client = await hass_client()
    resp = await client.post(
        "/api/repairs/issues/fix", json={"handler": DOMAIN, "issue_id": f"drift_{entry.entry_id}"}
    )
    assert resp.status == HTTPStatus.OK
    flow = await resp.json()
    resp = await client.post(f"/api/repairs/issues/fix/{flow['flow_id']}", json={})
    return await resp.json()


async def test_fix_pushes_the_settings_again(hass: HomeAssistant, hass_client, entry, device) -> None:
    async_fire_mqtt_message(hass, SENSOR, "21.486")
    await hass.async_block_till_done(wait_background_tasks=True)
    result = await _fix(hass, hass_client, entry)
    assert result["type"] == "create_entry"
    assert len(device.saves) == 1
    assert _issue(hass, entry) is None


async def test_failed_fix_keeps_the_issue(hass: HomeAssistant, hass_client, entry, device) -> None:
    async_fire_mqtt_message(hass, SENSOR, "21.486")
    await hass.async_block_till_done(wait_background_tasks=True)
    device.save_status = 500
    result = await _fix(hass, hass_client, entry)
    assert result == {**result, "type": "abort", "reason": "apply_failed"}
    assert _issue(hass, entry) is not None


async def test_fix_does_not_write_another_device_at_the_address(
    hass: HomeAssistant, hass_client, entry, device
) -> None:
    async_fire_mqtt_message(hass, SENSOR, "21.486")
    await hass.async_block_till_done(wait_background_tasks=True)
    device.config["info"] = {**device.config["info"], "macid": "btn_other"}
    result = await _fix(hass, hass_client, entry)
    assert result == {**result, "type": "abort", "reason": "apply_failed"}
    assert device.saves == []


async def test_restore_backup_detaches(hass: HomeAssistant, entry, device, mqtt_mock) -> None:
    await BackupStore(hass, "btn_918274").async_save_original(REFERENCE)
    runtime = entry.runtime_data
    await runtime.async_restore_backup()
    assert device.saves == [{k: v for k, v in REFERENCE.items() if k != "info"}]
    assert runtime.display.state.machine.state is State.DETACHED
    assert _issue(hass, entry) is None

    mqtt_mock.async_publish.reset_mock()
    async_fire_mqtt_message(hass, SENSOR, "21.486")
    await _refresh(hass)
    assert _issue(hass, entry) is None
    assert not mqtt_mock.async_publish.called
