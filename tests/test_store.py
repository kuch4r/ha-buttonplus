"""The original device config is backed up once per device and never overwritten."""

import logging
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util.file import WriteError

from custom_components.buttonplus.store import BackupError, BackupStore
from tests.common import load_device_config

MACID = "btn_918274"


def _original() -> dict:
    config = load_device_config("reference_3.1.9-V2")
    config["brokers"][0]["password"] = "s3cret-pw"
    return config


async def test_first_backup_is_kept(hass: HomeAssistant, hass_storage) -> None:
    store = BackupStore(hass, MACID)
    assert await store.async_load() is None

    assert await store.async_save_original(_original()) is True
    changed = _original()
    changed["core"]["brightness"] = 99
    assert await store.async_save_original(changed) is False

    reloaded = await BackupStore(hass, MACID).async_load()
    assert reloaded == _original()


async def test_backups_are_per_device(hass: HomeAssistant, hass_storage) -> None:
    await BackupStore(hass, MACID).async_save_original(_original())
    assert await BackupStore(hass, "btn_other").async_load() is None


async def test_remove_allows_a_new_backup(hass: HomeAssistant, hass_storage) -> None:
    store = BackupStore(hass, MACID)
    await store.async_save_original(_original())
    await store.async_remove()
    assert await store.async_load() is None
    assert await store.async_save_original({"core": {}}) is True


async def test_backup_content_is_never_logged(hass: HomeAssistant, hass_storage, caplog) -> None:
    caplog.set_level(logging.DEBUG, logger="custom_components.buttonplus")
    store = BackupStore(hass, MACID)
    await store.async_save_original(_original())
    await store.async_save_original(_original())
    await store.async_load()
    ours = [r.getMessage() for r in caplog.records if r.name.startswith("custom_components.buttonplus")]
    assert ours, "expected the store to log what it did"
    assert not any("s3cret-pw" in message for message in ours)


async def test_backup_file_is_private(hass: HomeAssistant, hass_storage) -> None:
    store = BackupStore(hass, MACID)
    assert store._store._private is True


async def test_failed_write_raises(hass: HomeAssistant, hass_storage) -> None:
    with (
        patch("homeassistant.helpers.storage.Store._async_write_data", side_effect=WriteError("disk full")),
        pytest.raises(BackupError),
    ):
        await BackupStore(hass, MACID).async_save_original(_original())
    assert await BackupStore(hass, MACID).async_load() is None
