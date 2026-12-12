"""Settings persist per entry as a draft and the last applied generation."""

import asyncio
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.buttonplus.core.settings import default_settings
from custom_components.buttonplus.store import SETTINGS_VERSION, SettingsStore

ENTRY_ID = "entry1"


def _changed():
    data = default_settings().to_dict()
    data["general"]["inactivity_timeout"] = 60
    return type(default_settings()).from_dict(data)


async def test_new_entry_has_default_draft_and_nothing_applied(hass: HomeAssistant, hass_storage) -> None:
    store = SettingsStore(hass, ENTRY_ID)
    await store.async_load()
    assert store.draft == default_settings()
    assert store.draft_generation == 0
    assert store.applied is None
    assert store.applied_generation is None


async def test_draft_and_applied_survive_a_restart(hass: HomeAssistant, hass_storage) -> None:
    store = SettingsStore(hass, ENTRY_ID)
    await store.async_load()
    assert await store.async_save_draft(_changed()) == 1
    await store.async_mark_applied(1, _changed())
    assert await store.async_save_draft(default_settings()) == 2

    reloaded = SettingsStore(hass, ENTRY_ID)
    await reloaded.async_load()
    assert reloaded.draft == default_settings()
    assert reloaded.draft_generation == 2
    assert reloaded.applied == _changed()
    assert reloaded.applied_generation == 1


async def test_older_draft_is_applied_as_pushed(hass: HomeAssistant, hass_storage) -> None:
    store = SettingsStore(hass, ENTRY_ID)
    await store.async_load()
    await store.async_save_draft(_changed())
    await store.async_save_draft(default_settings())
    await store.async_mark_applied(1, _changed())
    assert store.applied == _changed()
    assert store.applied_generation == 1
    assert store.draft == default_settings()


@pytest.mark.parametrize("generation", [0, 3])
async def test_unsaved_or_backwards_generation_is_refused(
    hass: HomeAssistant, hass_storage, generation: int
) -> None:
    store = SettingsStore(hass, ENTRY_ID)
    await store.async_load()
    await store.async_save_draft(_changed())
    await store.async_save_draft(default_settings())
    await store.async_mark_applied(1, _changed())
    with pytest.raises(ValueError):
        await store.async_mark_applied(generation, default_settings())
    assert store.applied_generation == 1


async def test_older_minor_version_goes_through_migration(hass: HomeAssistant, hass_storage) -> None:
    hass_storage[f"buttonplus.settings.{ENTRY_ID}"] = {
        "version": SETTINGS_VERSION,
        "minor_version": 0,
        "key": f"buttonplus.settings.{ENTRY_ID}",
        "data": {"draft": default_settings().to_dict(), "draft_generation": 3},
    }
    store = SettingsStore(hass, ENTRY_ID)
    await store.async_load()
    assert store.draft_generation == 3
    assert store.applied is None


async def test_remove_deletes_the_settings(hass: HomeAssistant, hass_storage) -> None:
    store = SettingsStore(hass, ENTRY_ID)
    await store.async_load()
    await store.async_save_draft(_changed())
    await store.async_remove()
    assert f"buttonplus.settings.{ENTRY_ID}" not in hass_storage


async def test_concurrent_saves_each_get_their_own_generation(hass: HomeAssistant, hass_storage) -> None:
    store = SettingsStore(hass, ENTRY_ID)
    await store.async_load()

    async def write() -> None:
        await asyncio.sleep(0)  # a real write yields to the event loop

    with patch.object(store, "_async_write", side_effect=write):
        first, second = await asyncio.gather(
            store.async_save_draft(_changed()), store.async_save_draft(default_settings())
        )
    assert (first, second) == (1, 2)
