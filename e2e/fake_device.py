"""A fake Button+ for the end-to-end smoke: the HTTP config API plus the device's MQTT side.

Stand-alone (runs in the HA image, which has aiohttp and paho-mqtt). It does what the
captured device did: echoes page/set to page/state and reports its light sensor.
"""

from __future__ import annotations

import asyncio
import copy
import json
import os

import paho.mqtt.client as mqtt
from aiohttp import web

with open(os.environ["CONFIG"], encoding="utf-8") as fixture:
    config = json.load(fixture)
base = f"buttonplus/{config['core']['deviceid']}"


async def get_config(_request: web.Request) -> web.Response:
    return web.json_response(config)


async def save_config(request: web.Request) -> web.Response:
    global config
    config = {"info": config["info"], **copy.deepcopy(await request.json())}
    print("configsave", flush=True)
    return web.Response(text="OK")


def on_connect(client: mqtt.Client, *_args: object) -> None:
    client.subscribe(f"{base}/page/set")


def on_message(client: mqtt.Client, _userdata: object, msg: mqtt.MQTTMessage) -> None:
    client.publish(f"{base}/page/state", msg.payload)


async def main() -> None:
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="fake-buttonplus")
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect_async(os.environ["MQTT_HOST"], 1883)
    client.loop_start()

    app = web.Application()
    app.router.add_get("/config", get_config)
    app.router.add_post("/configsave", save_config)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", 80).start()
    print("fake device ready", flush=True)
    while True:
        client.publish(f"{base}/sensor/sens2", "120.0")
        await asyncio.sleep(5)


asyncio.run(main())
