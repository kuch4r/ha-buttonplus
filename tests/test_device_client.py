"""HTTP client for the Button+ config API."""

import asyncio
from collections.abc import AsyncIterator

import pytest
from aiohttp import ClientError

from custom_components.buttonplus.device_client import (
    CannotConnect,
    DeviceClient,
    InvalidResponse,
    NotButtonPlus,
)
from tests.common import load_device_config

HOST = "192.0.2.6"
URL = f"http://{HOST}/config"


@pytest.fixture
async def client(aioclient_mock) -> AsyncIterator[DeviceClient]:
    session = aioclient_mock.create_session(asyncio.get_running_loop())
    yield DeviceClient(session, HOST)
    await session.close()


async def test_get_config_returns_device_config(client, aioclient_mock) -> None:
    config = load_device_config("reference_3.1.9-V2")
    aioclient_mock.get(URL, json=config)
    assert await client.get_config() == config


@pytest.mark.parametrize("exc", [TimeoutError(), ClientError()], ids=["timeout", "connection"])
async def test_unreachable_device(client, aioclient_mock, exc) -> None:
    aioclient_mock.get(URL, exc=exc)
    with pytest.raises(CannotConnect):
        await client.get_config()


@pytest.mark.parametrize(
    ("status", "text"),
    [(500, "{}"), (200, "<html>not json</html>"), (200, "[1, 2]")],
    ids=["http-error", "not-json", "not-an-object"],
)
async def test_invalid_response(client, aioclient_mock, status, text) -> None:
    aioclient_mock.get(URL, status=status, text=text)
    with pytest.raises(InvalidResponse):
        await client.get_config()


async def test_undecodable_body(client, aioclient_mock) -> None:
    aioclient_mock.get(URL, content=b"\xff\xfe\x00garbage")
    with pytest.raises(InvalidResponse):
        await client.get_config()


@pytest.mark.parametrize(
    "body",
    [
        {"status": "ok"},
        {"info": {"macid": "x"}},
        {"info": {"macid": "x", "connectors": 5}},
        {"info": {"connectors": [{"connector": 1, "type": 1}]}},
    ],
    ids=["no-info", "no-connectors", "connectors-not-a-list", "no-macid"],
)
async def test_other_device_is_not_button_plus(client, aioclient_mock, body) -> None:
    aioclient_mock.get(URL, json=body)
    with pytest.raises(NotButtonPlus):
        await client.get_config()
