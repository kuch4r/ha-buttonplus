"""Capture how a real Button+ behaves, so tests and the fake device are built from facts.

Read-only: reads `GET /config` and listens on MQTT while you perform each scenario on the device.
Credentials are redacted from every file written.

    .venv/bin/python -m tools.probe_device --host 192.168.0.6 --broker 192.168.0.62 \
        --username mqtt_user --out captures/

The broker password is read from the BUTTONPLUS_PROBE_PASSWORD environment variable.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import threading
import time
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, Protocol

SECRET_KEYS = {"password", "username", "ssid", "wifipassword"}
REDACTED = "REDACTED"

SCENARIOS: list[tuple[str, str]] = [
    ("idle", "Do nothing for about 30 seconds."),
    ("reboot", "Power-cycle the device and wait until the screen is back."),
    ("short_press", "Short-press one button on a bar, then one button next to the display."),
    ("long_press", "Long-press one button on a bar (hold about 1 second, then release)."),
    ("hold", "Hold one button on a bar for about 5 seconds, then release."),
    ("page_button", "Change the page using the buttons next to the display."),
    ("page_webui", "Change the page from the device web UI, if it offers that."),
]


class Listener(Protocol):
    def start(self, topic: str, on_message: Callable[[str, bytes, bool], None]) -> None: ...
    def stop(self) -> None: ...


def redact_config(config: dict[str, Any]) -> dict[str, Any]:
    """Copy of the config with every credential field replaced."""
    result = copy.deepcopy(config)

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key.lower() in SECRET_KEYS and isinstance(value, str) and value:
                    node[key] = REDACTED
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(result)
    return result


def secret_values(config: dict[str, Any]) -> set[str]:
    """Every non-empty credential value in the config, to scrub from MQTT payloads too."""
    found: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key.lower() in SECRET_KEYS and isinstance(value, str) and value:
                    found.add(value)
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(config)
    return found


def decode_payload(payload: bytes) -> dict[str, str]:
    try:
        return {"payload": payload.decode("utf-8")}
    except UnicodeDecodeError:
        return {"payload_hex": payload.hex()}


class Recorder:
    """Collects messages into the current section with time relative to the probe start."""

    def __init__(self, clock: Callable[[], float], secrets: Iterable[str]) -> None:
        self._clock = clock
        self._start = clock()
        self._secrets = sorted(secrets, key=len, reverse=True)
        self.sections: dict[str, list[dict[str, Any]]] = {}
        self.current = "retained"

    def begin(self, name: str) -> None:
        self.current = name
        self.sections.setdefault(name, [])

    def on_message(self, topic: str, payload: bytes, retain: bool) -> None:
        section = "retained" if retain and self.current == "retained" else self.current
        record: dict[str, Any] = {"t": round(self._clock() - self._start, 3), "topic": self._scrub(topic)}
        record.update({k: self._scrub(v) for k, v in decode_payload(payload).items()})
        record["retain"] = retain
        self.sections.setdefault(section, []).append(record)

    def _scrub(self, text: str) -> str:
        for secret in self._secrets:
            text = text.replace(secret, REDACTED)
        return text


def _summary(sections: dict[str, list[dict[str, Any]]]) -> str:
    lines = ["# Probe summary", ""]
    for name, records in sections.items():
        lines += [f"## {name}", ""]
        counts = Counter(r["topic"] for r in records)
        first = {}
        for r in records:
            first.setdefault(r["topic"], r.get("payload", r.get("payload_hex", "")))
        for topic, count in counts.items():
            lines.append(f"- `{topic}` x{count}: `{first[topic][:80]}`")
        if not records:
            lines.append("- (no messages)")
        lines.append("")
    return "\n".join(lines)


def run(
    *,
    get_config: Callable[[], dict[str, Any]],
    listener: Listener,
    prompt: Callable[[str], None],
    clock: Callable[[], float],
    out_dir: Path,
    topic: str,
    scenarios: list[tuple[str, str]],
    retained_wait: Callable[[], None] = lambda: None,
) -> Path:
    """Run every scenario and write the capture folder. Returns the folder."""
    out_dir.mkdir(parents=True, exist_ok=True)
    config = get_config()
    (out_dir / "config.json").write_text(
        json.dumps(redact_config(config), indent=2, ensure_ascii=False) + "\n"
    )

    recorder = Recorder(clock, secret_values(config))
    recorder.begin("retained")
    listener.start(topic, recorder.on_message)
    try:
        retained_wait()
        for name, instruction in scenarios:
            recorder.begin(name)
            prompt(f"[{name}] {instruction} Press Enter when done.")
    finally:
        listener.stop()

    for name, records in recorder.sections.items():
        text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records)
        (out_dir / f"{name}.jsonl").write_text(text)
    (out_dir / "summary.md").write_text(_summary(recorder.sections))
    return out_dir


class PahoListener:
    """Subscribes with paho-mqtt (installed with Home Assistant). Fails loudly if the broker refuses."""

    def __init__(
        self,
        host: str,
        port: int,
        username: str | None,
        password: str | None,
        *,
        client: Any = None,
        timeout: float = 10.0,
    ) -> None:
        if client is None:
            import paho.mqtt.client as mqtt

            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="buttonplus-probe")
        if username:
            client.username_pw_set(username, password)
        self._client, self._host, self._port, self._timeout = client, host, port, timeout
        self._ready = threading.Event()
        self._error: str | None = None

    def start(self, topic: str, on_message: Callable[[str, bytes, bool], None]) -> None:
        def on_connect(client: Any, _userdata: Any, _flags: Any, reason_code: Any, _props: Any) -> None:
            if reason_code.is_failure:
                self._fail(f"Broker refused connection: {reason_code}")
            else:
                client.subscribe(topic)

        def on_subscribe(_client: Any, _userdata: Any, _mid: Any, reason_codes: Any, _props: Any) -> None:
            failed = [code for code in reason_codes if code.is_failure]
            if failed:
                self._fail(f"Broker refused subscription to {topic}: {failed[0]}")
            self._ready.set()

        self._client.on_connect = on_connect
        self._client.on_subscribe = on_subscribe
        self._client.on_message = lambda _c, _u, msg: on_message(msg.topic, msg.payload, bool(msg.retain))
        self._client.connect(self._host, self._port)
        self._client.loop_start()
        if not self._ready.wait(self._timeout):
            self._fail(f"No answer from broker {self._host}:{self._port} within {self._timeout} s")
        if self._error:
            self.stop()
            raise ConnectionError(self._error)

    def _fail(self, error: str) -> None:
        self._error = error
        self._ready.set()

    def stop(self) -> None:
        self._client.loop_stop()
        self._client.disconnect()


def _http_get_config(host: str) -> dict[str, Any]:
    with urllib.request.urlopen(f"http://{host}/config", timeout=10) as response:  # noqa: S310
        return json.loads(response.read())


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--host", required=True, help="Button+ IP or hostname")
    parser.add_argument("--broker", required=True, help="MQTT broker the device uses")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--username")
    parser.add_argument("--topic", default="#", help="MQTT subscription (default: everything)")
    parser.add_argument("--out", type=Path, default=Path("captures"))
    parser.add_argument(
        "--retained-wait", type=float, default=3.0, help="Seconds to collect retained messages"
    )
    args = parser.parse_args(argv)

    out = args.out / time.strftime("%Y%m%d-%H%M%S")
    listener = PahoListener(
        args.broker, args.port, args.username, os.environ.get("BUTTONPLUS_PROBE_PASSWORD")
    )
    run(
        get_config=lambda: _http_get_config(args.host),
        listener=listener,
        prompt=input,
        clock=time.monotonic,
        out_dir=out,
        topic=args.topic,
        scenarios=SCENARIOS,
        retained_wait=lambda: time.sleep(args.retained_wait),
    )
    print(f"Captures written to {out}. Check them, then attach the folder (zip) to the session.")


if __name__ == "__main__":
    main()
