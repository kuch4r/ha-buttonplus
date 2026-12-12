"""The applier pushes the draft, verifies it by reading /config back, and only then promotes it."""

import asyncio

import pytest
from aiohttp import ClientSession
from homeassistant.core import HomeAssistant

from custom_components.buttonplus.core.apply_state import Machine, State
from custom_components.buttonplus.core.settings import DeviceSettings, default_settings
from custom_components.buttonplus.device_client import DeviceClient
from custom_components.buttonplus.runtime.applier import Applier, ApplyError
from custom_components.buttonplus.runtime.device_state import DeviceState
from custom_components.buttonplus.store import SettingsStore
from tests.common import load_device_config
from tests.fake_device import FakeDevice

BROKER = {"host": "192.0.2.62", "port": 1883, "username": "buttonplus", "password": "REDACTED"}
LIVE = Machine(State.LIVE)


def _settings(fontsize: int) -> DeviceSettings:
    data = default_settings().to_dict()
    data["home"]["widgets"][0]["fontsize"] = fontsize
    return DeviceSettings.from_dict(data)


@pytest.fixture
async def device(socket_enabled):
    async with FakeDevice(load_device_config("reference_3.1.9-V2")) as fake:
        yield fake


@pytest.fixture
async def store(hass: HomeAssistant, hass_storage) -> SettingsStore:
    store = SettingsStore(hass, "entry1")
    await store.async_load()
    await store.async_save_draft(_settings(3))
    return store


@pytest.fixture
async def applier(device, store):
    async with ClientSession() as session:
        client = DeviceClient(session, device.host)
        yield Applier(client, store, BROKER, state=DeviceState(LIVE), verify_timeout=0.5, poll_interval=0.01)


async def test_push_verify_promote(applier, device, store) -> None:
    await applier.async_apply()
    assert [item["fontsize"] for item in device.saves[-1]["displayitems"]] == [3]
    assert store.applied == _settings(3)
    assert store.applied_generation == store.draft_generation
    assert applier.machine == Machine(State.SYNCING)


async def test_device_rebooting_after_save_is_waited_for(applier, device, store) -> None:
    device.failing_reads = 3
    await applier.async_apply()
    assert store.applied == _settings(3)


async def test_rejected_save_leaves_applied_untouched(applier, device, store) -> None:
    device.save_status = 500
    with pytest.raises(ApplyError):
        await applier.async_apply()
    assert store.applied is None
    assert applier.machine == Machine(State.SYNCING)


async def test_config_not_kept_by_the_device_fails_verification(applier, device, store) -> None:
    device.keep_saves = False
    with pytest.raises(ApplyError):
        await applier.async_apply()
    assert len(device.saves) == 1
    assert store.applied is None
    assert applier.machine == Machine(State.SYNCING)


async def test_unreachable_device_fails_without_pushing(applier, device, store) -> None:
    await device.stop()
    with pytest.raises(ApplyError):
        await applier.async_apply()
    assert store.applied is None


async def test_another_device_at_the_address_is_not_written(device, store) -> None:
    async with ClientSession() as session:
        client = DeviceClient(session, device.host)
        state = DeviceState(LIVE)
        applier = Applier(client, store, BROKER, state=state, macid="btn_other", verify_timeout=0.5)
        with pytest.raises(ApplyError):
            await applier.async_apply()
    assert device.saves == []
    assert store.applied is None


async def test_device_silent_on_mqtt_is_applied_over_http(applier, device, store) -> None:
    applier.machine = Machine(State.OFFLINE)
    await applier.async_apply()
    assert len(device.saves) == 1
    assert store.applied == store.draft


async def test_newer_draft_saved_during_an_apply_is_applied_after_it(applier, device, store) -> None:
    first = asyncio.create_task(applier.async_apply())
    await asyncio.sleep(0)
    generation = await store.async_save_draft(_settings(4))
    await asyncio.gather(first, applier.async_apply())

    assert [save["displayitems"][0]["fontsize"] for save in device.saves] == [3, 4]
    assert store.applied == _settings(4)
    assert store.applied_generation == generation
    assert applier.machine == Machine(State.SYNCING)


async def test_verified_push_is_recorded_even_if_the_queued_newer_draft_fails(applier, device, store) -> None:
    pushed = store.draft_generation
    first = asyncio.create_task(applier.async_apply())
    await asyncio.sleep(0)
    await store.async_save_draft(_settings(4))
    second = asyncio.create_task(applier.async_apply())
    await first
    device.save_status = 500
    with pytest.raises(ApplyError):
        await second

    assert store.applied == _settings(3)
    assert store.applied_generation == pushed
    assert store.draft == _settings(4)
