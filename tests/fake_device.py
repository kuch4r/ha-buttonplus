"""A fake Button+ HTTP config API, built from captured device configs.

Only behaviour seen on the real device lives here. Unknowns (restart after save,
response body of /configsave) stay out until the probe captures settle them.
"""

from __future__ import annotations

import copy
from typing import Any, Self

from aiohttp import web
from aiohttp.test_utils import TestServer


class FakeDevice:
    def __init__(self, config: dict[str, Any]) -> None:
        self.config = copy.deepcopy(config)
        self.saves: list[dict[str, Any]] = []
        self.save_status = 200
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
        return web.json_response(self.config)

    async def _save_config(self, request: web.Request) -> web.Response:
        if self.save_status != 200:
            return web.Response(status=self.save_status)
        body = await request.json()
        self.saves.append(body)
        self.config = {"info": self.config["info"], **copy.deepcopy(body)}
        return web.Response(text="OK")
