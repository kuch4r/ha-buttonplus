"""Probe script: captures are complete and contain no credentials."""

import json

import pytest

from tests.common import load_device_config
from tools import probe_device

SECRET = "s3cret-broker-pw"


def _device_config() -> dict:
    config = load_device_config("reference_3.1.9-V2")
    config["brokers"][0]["username"] = "mqtt_user"
    config["brokers"][0]["password"] = SECRET
    return config


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class FakeListener:
    """Replays a recorded session: messages appear while the owner performs each scenario."""

    def __init__(self, clock: FakeClock) -> None:
        self.clock = clock
        self.on_message = None
        self.subscribed: list[str] = []

    def start(self, topic: str, on_message) -> None:
        self.subscribed.append(topic)
        self.on_message = on_message
        on_message("buttonplus/btn_kitchen/button/3-0/label", b"Home", True)

    def emit(self, topic: str, payload: bytes) -> None:
        self.clock.now += 0.5
        self.on_message(topic, payload, False)

    def stop(self) -> None:
        self.on_message = None


def _run(tmp_path, scenarios=None):
    clock = FakeClock()
    listener = FakeListener(clock)
    prompts: list[str] = []

    def prompt(text: str) -> None:
        prompts.append(text)
        listener.emit("buttonplus/btn_kitchen/button/5-1/click", b"pressed")
        listener.emit("buttonplus/btn_kitchen/debug", f"broker pw {SECRET}".encode())

    out = probe_device.run(
        get_config=_device_config,
        listener=listener,
        prompt=prompt,
        clock=clock,
        out_dir=tmp_path,
        topic="#",
        scenarios=scenarios or probe_device.SCENARIOS,
    )
    return out, listener, prompts


def test_redact_config_replaces_credentials_only() -> None:
    redacted = probe_device.redact_config(_device_config())
    assert redacted["brokers"][0]["password"] == "REDACTED"
    assert redacted["brokers"][0]["username"] == "REDACTED"
    assert redacted["brokers"][0]["port"] == 1883
    assert redacted["info"]["macid"] == "btn_918274"


def test_secret_values_found_anywhere() -> None:
    assert probe_device.secret_values(_device_config()) == {"mqtt_user", SECRET}


def test_run_writes_config_retained_and_one_file_per_scenario(tmp_path) -> None:
    out, listener, prompts = _run(tmp_path)
    assert listener.subscribed == ["#"]
    assert len(prompts) == len(probe_device.SCENARIOS)
    names = {p.name for p in out.iterdir()}
    assert {"config.json", "retained.jsonl", "summary.md"} <= names
    for name, _ in probe_device.SCENARIOS:
        assert f"{name}.jsonl" in names


def test_messages_are_assigned_to_their_scenario_with_relative_time(tmp_path) -> None:
    out, _, _ = _run(tmp_path, scenarios=[("short_press", "Press a button")])
    retained = [json.loads(line) for line in (out / "retained.jsonl").read_text().splitlines()]
    assert retained == [
        {"t": 0.0, "topic": "buttonplus/btn_kitchen/button/3-0/label", "payload": "Home", "retain": True}
    ]
    records = [json.loads(line) for line in (out / "short_press.jsonl").read_text().splitlines()]
    assert [r["topic"] for r in records] == [
        "buttonplus/btn_kitchen/button/5-1/click",
        "buttonplus/btn_kitchen/debug",
    ]
    assert records[0]["t"] == 0.5


def test_no_credentials_in_any_output(tmp_path) -> None:
    out, _, _ = _run(tmp_path)
    for path in out.iterdir():
        text = path.read_text()
        assert SECRET not in text, path.name
        assert "mqtt_user" not in text, path.name


def test_summary_lists_topics_per_scenario(tmp_path) -> None:
    out, _, _ = _run(tmp_path, scenarios=[("short_press", "Press a button")])
    summary = (out / "summary.md").read_text()
    assert "## short_press" in summary
    assert "`buttonplus/btn_kitchen/button/5-1/click` x1: `pressed`" in summary


def test_binary_payload_is_kept_as_hex(tmp_path) -> None:
    assert probe_device.decode_payload(b"\xff\x00") == {"payload_hex": "ff00"}
    assert probe_device.decode_payload(b"21.5") == {"payload": "21.5"}


class _Code:
    def __init__(self, failure: bool) -> None:
        self.is_failure = failure

    def __str__(self) -> str:
        return "Not authorized" if self.is_failure else "Success"


class FakePahoClient:
    """Answers like a broker: CONNACK on loop start, SUBACK on subscribe."""

    def __init__(self, connect_fails=False, subscribe_fails=False, silent=False) -> None:
        self.connect_fails, self.subscribe_fails, self.silent = connect_fails, subscribe_fails, silent
        self.on_connect = self.on_subscribe = self.on_message = None
        self.stopped = False

    def connect(self, host, port) -> None:
        pass

    def loop_start(self) -> None:
        if not self.silent:
            self.on_connect(self, None, None, _Code(self.connect_fails), None)

    def subscribe(self, topic) -> None:
        self.on_subscribe(self, None, 1, [_Code(self.subscribe_fails)], None)

    def loop_stop(self) -> None:
        self.stopped = True

    def disconnect(self) -> None:
        pass


def _listener(client) -> probe_device.PahoListener:
    return probe_device.PahoListener("broker", 1883, None, None, client=client, timeout=0.01)


def test_listener_starts_when_broker_accepts() -> None:
    client = FakePahoClient()
    _listener(client).start("#", lambda *_: None)
    assert not client.stopped


@pytest.mark.parametrize(
    ("client", "message"),
    [
        (FakePahoClient(connect_fails=True), "refused connection"),
        (FakePahoClient(subscribe_fails=True), "refused subscription"),
        (FakePahoClient(silent=True), "No answer"),
    ],
    ids=["connect", "subscribe", "timeout"],
)
def test_listener_fails_loudly_instead_of_capturing_nothing(client, message) -> None:
    with pytest.raises(ConnectionError, match=message):
        _listener(client).start("#", lambda *_: None)
    assert client.stopped
