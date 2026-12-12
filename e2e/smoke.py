"""End-to-end smoke against e2e/docker-compose.yml: onboard, page with the device button, clock visible.

Drives HA only through its public API (REST flows and websocket), the way a user and the
panel do, and watches the broker from outside like the device would.
"""

from __future__ import annotations

import asyncio
import os
import queue
import re
import sys
import time
from collections.abc import Callable
from typing import Any

import aiohttp
import paho.mqtt.client as mqtt

HA = f"http://127.0.0.1:{os.environ.get('HA_PORT', '18123')}"
MQTT_PORT = int(os.environ.get("MQTT_PORT", "18830"))
BASE = "buttonplus/btn_kitchen"
CLIENT_ID = f"{HA}/"
CLOCK = re.compile(r"^\d{2}:\d{2}$")


def step(text: str) -> None:
    print(f"--- {text}", flush=True)


class Broker:
    """Everything published under the device's topics, as (topic, payload, retain)."""

    def __init__(self) -> None:
        self.messages: queue.Queue[tuple[str, str, bool]] = queue.Queue()
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="e2e-observer")
        self.client.on_connect = lambda c, *_: c.subscribe(f"{BASE}/#")
        self.client.on_message = lambda _c, _u, m: self.messages.put((m.topic, m.payload.decode(), m.retain))
        self.client.connect("127.0.0.1", MQTT_PORT)
        self.client.loop_start()

    def drain(self) -> None:
        while not self.messages.empty():
            self.messages.get_nowait()

    async def wait_for(
        self, what: str, match: Callable[[str, str], bool], seconds: float = 90
    ) -> tuple[str, str]:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            try:
                topic, payload, _retain = self.messages.get_nowait()
            except queue.Empty:
                await asyncio.sleep(0.2)
                continue
            if match(topic, payload):
                return topic, payload
        raise AssertionError(f"timed out waiting for {what}")

    def publish(self, topic: str, payload: str) -> None:
        self.client.publish(topic, payload).wait_for_publish(5)


async def wait_for_ha(session: aiohttp.ClientSession) -> None:
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        try:
            async with session.get(f"{HA}/api/onboarding") as resp:
                if resp.status == 200:
                    return
        except aiohttp.ClientError:
            pass
        await asyncio.sleep(2)
    raise AssertionError("HA did not start")


async def onboard(session: aiohttp.ClientSession) -> str:
    user = {
        "client_id": CLIENT_ID,
        "name": "E2E",
        "username": "e2e",
        "password": "e2e-password",
        "language": "en",
    }
    async with session.post(f"{HA}/api/onboarding/users", json=user) as resp:
        assert resp.status == 200, await resp.text()
        code = (await resp.json())["auth_code"]
    token = {"grant_type": "authorization_code", "code": code, "client_id": CLIENT_ID}
    async with session.post(f"{HA}/auth/token", data=token) as resp:
        assert resp.status == 200, await resp.text()
        return (await resp.json())["access_token"]


class Flow:
    def __init__(self, session: aiohttp.ClientSession, token: str) -> None:
        self.session = session
        self.headers = {"Authorization": f"Bearer {token}"}

    async def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        async with self.session.post(f"{HA}{path}", json=body, headers=self.headers) as resp:
            result = await resp.json()
            assert resp.status == 200, result
            return result

    async def start(self, handler: str) -> dict[str, Any]:
        return await self._post("/api/config/config_entries/flow", {"handler": handler})

    async def submit(self, flow: dict[str, Any], expect_step: str, data: dict[str, Any]) -> dict[str, Any]:
        assert flow.get("step_id") == expect_step and not flow.get("errors"), flow
        return await self._post(f"/api/config/config_entries/flow/{flow['flow_id']}", data)


class Websocket:
    def __init__(self, ws: aiohttp.ClientWebSocketResponse) -> None:
        self.ws = ws
        self.next_id = 1

    @classmethod
    async def connect(cls, session: aiohttp.ClientSession, token: str) -> Websocket:
        ws = await session.ws_connect(f"{HA}/api/websocket")
        assert (await ws.receive_json())["type"] == "auth_required"
        await ws.send_json({"type": "auth", "access_token": token})
        assert (await ws.receive_json())["type"] == "auth_ok"
        return cls(ws)

    async def call(self, msg_type: str, **data: Any) -> Any:
        msg_id, self.next_id = self.next_id, self.next_id + 1
        await self.ws.send_json({"id": msg_id, "type": msg_type, **data})
        while True:
            reply = await asyncio.wait_for(self.ws.receive_json(), 120)
            if reply.get("id") == msg_id and reply["type"] == "result":
                assert reply["success"], reply
                return reply["result"]


async def main() -> None:
    broker = Broker()
    async with aiohttp.ClientSession() as session:
        step("waiting for HA")
        await wait_for_ha(session)
        token = await onboard(session)
        flows = Flow(session, token)

        step("MQTT integration")
        flow = await flows.start("mqtt")
        flow = await flows.submit(
            flow,
            "broker",
            {
                "broker": "mosquitto",
                "port": 1883,
                "other_settings": {"set_client_cert": False, "set_ca_cert": "off"},
            },
        )
        assert flow["type"] == "create_entry", flow

        step("onboard the Button+")
        flow = await flows.start("buttonplus")
        assert flow["type"] == "menu", flow
        flow = await flows.submit(flow, "user", {"next_step_id": "manual"})
        flow = await flows.submit(flow, "manual", {"host": "fakedevice"})
        flow = await flows.submit(flow, "name", {"name": "Kitchen"})
        flow = await flows.submit(flow, "broker", {"host": "mosquitto", "port": 1883})
        assert flow["type"] == "create_entry", flow
        assert flow["result"]["state"] == "loaded", flow

        ws = await Websocket.connect(session, token)
        (device,) = await ws.call("buttonplus/devices")
        assert device["macid"] == "btn_918274", device

        step("apply the default settings (Home with a clock)")
        draft = await ws.call("buttonplus/settings/get", entry_id=device["entry_id"])
        broker.drain()
        await ws.call(
            "buttonplus/settings/apply",
            entry_id=device["entry_id"],
            settings=draft["settings"],
            revision=draft["revision"],
        )
        status = await ws.call("buttonplus/device/status", entry_id=device["entry_id"])
        assert status["applied_revision"] == status["revision"], status

        step("clock visible")
        topic, payload = await broker.wait_for(
            "a clock value",
            lambda t, p: (
                t.startswith(f"{BASE}/displayitem/") and t.endswith("/value/set") and bool(CLOCK.match(p))
            ),
        )
        print(f"{topic} = {payload}")

        step("page with the device's next button")
        broker.drain()
        broker.publish(f"{BASE}/button/4-0/pushbutton", '{"event_type":"click"}')
        await broker.wait_for("page/set from HA", lambda t, p: t == f"{BASE}/page/set" and p == "1")
        await broker.wait_for(
            "page/state from the device", lambda t, p: t == f"{BASE}/page/state" and p == "1"
        )

        async with session.get(f"{HA}/api/states", headers=flows.headers) as resp:
            states = await resp.json()
        page = [
            s
            for s in states
            if s["entity_id"].startswith("select.") and "home" in s["attributes"].get("options", [])
        ]
        assert page and page[0]["state"] == "home", page
    step("passed")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except AssertionError as err:
        print(f"FAILED: {err}", file=sys.stderr)
        sys.exit(1)
