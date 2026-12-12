"""The fake device answers like the real one, so the client can be tested over real HTTP."""

import pytest
from aiohttp import ClientSession

from custom_components.buttonplus.device_client import CannotConnect, DeviceClient, InvalidResponse
from tests.common import load_device_config
from tests.fake_device import FakeDevice


@pytest.fixture
async def device(socket_enabled):
    async with FakeDevice(load_device_config("reference_3.1.9-V2")) as fake:
        yield fake


@pytest.fixture
async def client(device):
    async with ClientSession() as session:
        yield DeviceClient(session, device.host)


async def test_round_trip_keeps_info_and_applies_change(device, client) -> None:
    config = await client.get_config()
    config["core"]["brightness"] = 80
    await client.save_config(config)

    assert device.saves == [{k: v for k, v in config.items() if k != "info"}]
    again = await client.get_config()
    assert again["core"]["brightness"] == 80
    assert again["info"] == config["info"]


async def test_rejects_save_when_told_to(device, client) -> None:
    device.save_status = 500
    with pytest.raises(InvalidResponse):
        await client.save_config(await client.get_config())
    assert device.saves == []


async def test_offline_device(device, client) -> None:
    await device.stop()
    with pytest.raises(CannotConnect):
        await client.get_config()
