"""Backup download (admin only), diagnostics (redacted) and cleanup when the entry is removed."""

from http import HTTPStatus
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import get_diagnostics_for_config_entry

from custom_components.buttonplus.const import CONF_BROKER, CONF_CONNECTORS, CONF_FIRMWARE, DOMAIN
from custom_components.buttonplus.core.settings import default_settings
from custom_components.buttonplus.store import BackupStore, SettingsStore
from tests.common import load_device_config

MACID = "btn_918274"


@pytest.fixture
async def entry(hass: HomeAssistant) -> MockConfigEntry:
    config = load_device_config("reference_3.1.9-V2")
    config["brokers"][0]["password"] = "broker-secret"
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Kitchen",
        unique_id=MACID,
        data={
            "host": "192.0.2.10",
            "macid": MACID,
            "device_id": "btn_kitchen",
            CONF_CONNECTORS: config["info"]["connectors"],
            CONF_FIRMWARE: "3.1.9-V2",
            CONF_BROKER: {
                "host": "192.0.2.62",
                "port": 1883,
                "username": "mqtt_user",
                "password": "entry-secret",
            },
        },
    )
    entry.add_to_hass(hass)
    with (
        patch("custom_components.buttonplus.mqtt.async_wait_for_mqtt_client", return_value=True),
        patch("custom_components.buttonplus.runtime.DeviceClient.get_config", return_value=config),
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


async def test_admin_downloads_backup(hass: HomeAssistant, entry, hass_client) -> None:
    original = load_device_config("reference_3.1.9-V2")
    await BackupStore(hass, MACID).async_save_original(original)
    resp = await (await hass_client()).get(f"/api/buttonplus/backup/{entry.entry_id}")
    assert resp.status == HTTPStatus.OK
    assert "attachment" in resp.headers["Content-Disposition"]
    assert await resp.json() == original


async def test_non_admin_cannot_download_backup(
    hass: HomeAssistant, entry, hass_client, hass_read_only_access_token
) -> None:
    await BackupStore(hass, MACID).async_save_original(load_device_config("reference_3.1.9-V2"))
    resp = await (await hass_client(hass_read_only_access_token)).get(
        f"/api/buttonplus/backup/{entry.entry_id}"
    )
    assert resp.status == HTTPStatus.UNAUTHORIZED


async def test_anonymous_cannot_download_backup(hass: HomeAssistant, entry, hass_client_no_auth) -> None:
    resp = await (await hass_client_no_auth()).get(f"/api/buttonplus/backup/{entry.entry_id}")
    assert resp.status == HTTPStatus.UNAUTHORIZED


@pytest.mark.parametrize("entry_id", ["missing-backup", "unknown-entry"])
async def test_backup_not_found(hass: HomeAssistant, entry, hass_client, entry_id) -> None:
    target = entry.entry_id if entry_id == "missing-backup" else "nope"
    resp = await (await hass_client()).get(f"/api/buttonplus/backup/{target}")
    assert resp.status == HTTPStatus.NOT_FOUND


async def test_diagnostics_redact_secrets(hass: HomeAssistant, entry, hass_client) -> None:
    diagnostics = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    assert diagnostics["online"] is True
    assert diagnostics["backup_stored"] is False
    assert diagnostics["device_config"]["info"]["macid"] == MACID
    text = str(diagnostics)
    assert "secret" not in text
    assert "mqtt_user" not in text


async def test_removing_entry_deletes_backup(hass: HomeAssistant, entry) -> None:
    store = BackupStore(hass, MACID)
    await store.async_save_original(load_device_config("reference_3.1.9-V2"))
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert await store.async_load() is None


async def test_removing_entry_deletes_settings(hass: HomeAssistant, entry, hass_storage) -> None:
    store = SettingsStore(hass, entry.entry_id)
    await store.async_load()
    await store.async_save_draft(default_settings())
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert f"buttonplus.settings.{entry.entry_id}" not in hass_storage
