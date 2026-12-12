"""A fake Button+ HTTP config API, built from captured device configs.

Only behaviour seen on the real device is the default. Unknowns (restart after save,
response body of /configsave) are opt-in knobs for tests until a real push settles them.
"""

from __future__ import annotations

import copy
from typing import Any, Self

from aiohttp import web
from aiohttp.test_utils import TestServer

from custom_components.buttonplus.core.topics import Topics


class FakeDevice:
    def __init__(self, config: dict[str, Any]) -> None:
        self.config = copy.deepcopy(config)
        self.saves: list[dict[str, Any]] = []
        self._unavailable = 0
        self.save_status = 200
        self.keep_saves = True  # False: accept /configsave but keep the old config
        self.failing_reads = 0  # GETs after a save that answer 503, like a rebooting device
        app = web.Application()
        app.router.add_get("/config", self._get_config)
        app.router.add_post("/configsave", self._save_config)
        self._server = TestServer(app, host="127.0.0.1")

    @property
    def host(self) -> str:
        return f"127.0.0.1:{self._server.port}"

    async def __aenter__(self) -> Self:
        await self._server.start_server()
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.stop()

    async def stop(self) -> None:
        await self._server.close()

    async def _get_config(self, _request: web.Request) -> web.Response:
        if self._unavailable:
            self._unavailable -= 1
            return web.Response(status=503)
        return web.json_response(self.config)

    async def _save_config(self, request: web.Request) -> web.Response:
        if self.save_status != 200:
            return web.Response(status=self.save_status)
        body = await request.json()
        self.saves.append(body)
        self._unavailable = self.failing_reads
        if self.keep_saves:
            self.config = {"info": self.config["info"], **copy.deepcopy(body)}
        return web.Response(text="OK")


class FakeMqttDevice:
    """MQTT side of the fake device, shaped on the probe captures.

    No availability/LWT topic: the device is only noticed through what it publishes
    (sensors and brightness every 10 s). A reboot forgets everything HA showed on it.
    """

    def __init__(self, device_id: str = "btn_kitchen") -> None:
        self.topics = Topics(device_id)
        self.shown: dict[str, str] = {}
        self.received: list[tuple[str, str, bool]] = []

    async def receive(self, topic: str, payload: str, retain: bool) -> None:
        self.received.append((topic, payload, retain))
        self.shown[topic] = payload

    def periodic(self) -> list[tuple[str, str]]:
        """What the device publishes every 10 s."""
        return [
            (self.topics.sensor("sens2"), "127.002"),
            (self.topics.brightness_state, "70"),
            (self.topics.sensor("sens1"), "21.486"),
        ]

    def reboot(self) -> list[tuple[str, str]]:
        """Forget what was shown; returns the first messages after boot."""
        self.shown.clear()
        return self.periodic()
