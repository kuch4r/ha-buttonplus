"""HTTP client for the Button+ config API (`GET /config`, `POST /configsave`)."""

from __future__ import annotations

import json
import re
from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout

TIMEOUT = ClientTimeout(total=10)


# The macid names files (backups), so it may not contain path characters.
_MACID = re.compile(r"[A-Za-z0-9_-]{1,64}")


class DeviceError(Exception):
    """Base error for talking to a Button+ device."""


class CannotConnect(DeviceError):
    """The device did not answer."""


class InvalidResponse(DeviceError):
    """The device answered with an error or something that is not a JSON object."""


class NotButtonPlus(DeviceError):
    """The host answered, but not like a Button+ device."""


class DeviceClient:
    """Talks to one device over plain HTTP. The host may change; the device is identified by macid."""

    def __init__(self, session: ClientSession, host: str, timeout: ClientTimeout = TIMEOUT) -> None:
        self._session = session
        self.host = host
        self._timeout = timeout

    async def get_config(self) -> dict[str, Any]:
        """Full device config, including the read-only `info` section."""
        try:
            async with self._session.get(
                f"http://{self.host}/config", timeout=self._timeout, allow_redirects=False
            ) as resp:
                status, body = resp.status, await resp.read()
        except (TimeoutError, ClientError) as err:
            raise CannotConnect(f"{self.host} did not answer: {err!r}") from err
        if status != 200:
            raise InvalidResponse(f"{self.host} answered HTTP {status}")
        try:
            config = json.loads(body)
        except ValueError as err:
            raise InvalidResponse(f"{self.host} did not answer with JSON") from err
        if not isinstance(config, dict):
            raise InvalidResponse(f"{self.host} did not answer with a JSON object")
        info = config.get("info")
        if (
            not isinstance(info, dict)
            or not isinstance(info.get("macid"), str)
            or not _MACID.fullmatch(info["macid"])
        ):
            raise NotButtonPlus(f"{self.host} is not a Button+ device")
        connectors = info.get("connectors")
        if not isinstance(connectors, list) or not connectors:
            raise NotButtonPlus(f"{self.host} is not a Button+ device")
        return config

    async def save_config(self, config: dict[str, Any]) -> None:
        """Post the config without the read-only `info` section."""
        body = {key: value for key, value in config.items() if key != "info"}
        try:
            async with self._session.post(
                f"http://{self.host}/configsave", json=body, timeout=self._timeout, allow_redirects=False
            ) as resp:
                status = resp.status
        except (TimeoutError, ClientError) as err:
            raise CannotConnect(f"{self.host} did not answer: {err!r}") from err
        if not 200 <= status < 300:
            raise InvalidResponse(f"{self.host} rejected the config with HTTP {status}")
