"""One shared daily fetch of the Button+ firmware list for all devices."""

from __future__ import annotations

import logging
from datetime import timedelta

import aiohttp
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN
from .core.firmware import HEADERS, URL, Release, parse_releases

_LOGGER = logging.getLogger(__name__)
INTERVAL = timedelta(days=1)
TIMEOUT = aiohttp.ClientTimeout(total=30)


class FirmwareList(DataUpdateCoordinator[list[Release]]):
    """A failed fetch keeps the releases from the last good one."""

    def __init__(self, hass: HomeAssistant) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=None, name="Button+ firmware list", update_interval=INTERVAL
        )

    async def _async_update_data(self) -> list[Release]:
        try:
            async with async_get_clientsession(self.hass).get(
                URL, headers=HEADERS, timeout=TIMEOUT
            ) as response:
                response.raise_for_status()
                releases = parse_releases(await response.json(content_type=None))
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise UpdateFailed(f"Cannot read the firmware list: {err}") from err
        if not releases:
            raise UpdateFailed("The firmware list has no releases")
        return releases


@callback
def firmware_list(hass: HomeAssistant) -> FirmwareList:
    """The shared list; created, and first fetched in the background, on first use."""
    data = hass.data.setdefault(DOMAIN, {})
    if "firmware" not in data:
        data["firmware"] = coordinator = FirmwareList(hass)
        hass.async_create_background_task(coordinator.async_refresh(), "buttonplus firmware list")
    return data["firmware"]
