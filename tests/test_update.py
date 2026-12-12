"""Firmware update entity: one shared daily fetch of the release list."""

import json
from datetime import timedelta
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.buttonplus.core.firmware import URL
from tests.test_display import entry, settings  # noqa: F401

UPDATE = "update.kitchen_firmware"
CAPTURED = json.loads((Path(__file__).parent / "fixtures/firmware/list.json").read_text())
NEWER = {
    "Version": "3.2.0-V2",
    "Date": "2026-12-01T10:00:00+00:00",
    "FirmwareType": 0,
    "Stable": True,
    "PSRAM": True,
    "Description": "- New things",
}


@pytest.fixture
def releases(aioclient_mock):
    aioclient_mock.get(URL, json=CAPTURED)
    return aioclient_mock


async def _fetched(hass: HomeAssistant) -> None:
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_device_ahead_of_the_list_is_up_to_date(
    hass: HomeAssistant,
    releases,
    entry,  # noqa: F811
) -> None:
    await _fetched(hass)
    state = hass.states.get(UPDATE)
    assert state.state == "off"
    assert state.attributes["installed_version"] == "3.1.9-V2"
    assert state.attributes["latest_version"] == "3.1.9-V2"


async def test_the_required_header_is_sent_once(
    hass: HomeAssistant,
    releases,
    entry,  # noqa: F811
) -> None:
    await _fetched(hass)
    assert releases.call_count == 1
    _method, _url, _data, headers = releases.mock_calls[0]
    assert headers["Content-Type"] == "application/json"


async def test_a_newer_release_is_offered_with_notes(
    hass: HomeAssistant,
    aioclient_mock,
    entry,  # noqa: F811
) -> None:
    aioclient_mock.get(URL, json=[NEWER, *CAPTURED])
    await hass.data["buttonplus"]["firmware"].async_refresh()
    await _fetched(hass)
    state = hass.states.get(UPDATE)
    assert state.state == "on"
    assert state.attributes["latest_version"] == "3.2.0-V2"
    assert state.attributes["release_summary"] == "- New things"


async def test_a_server_error_keeps_the_last_list(
    hass: HomeAssistant,
    aioclient_mock,
    entry,  # noqa: F811
) -> None:
    aioclient_mock.get(URL, json=[NEWER])
    await hass.data["buttonplus"]["firmware"].async_refresh()
    await _fetched(hass)
    aioclient_mock.clear_requests()
    aioclient_mock.get(URL, status=500)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(days=1, minutes=1))
    await _fetched(hass)
    assert aioclient_mock.call_count == 1
    state = hass.states.get(UPDATE)
    assert state.state == "on"
    assert state.attributes["latest_version"] == "3.2.0-V2"
