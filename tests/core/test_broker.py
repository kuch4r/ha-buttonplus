"""Broker address checks: the device needs an address it can reach, not HA's internal one."""

import pytest

from custom_components.buttonplus.core.broker import broker_host, device_broker, unreachable_from_device


@pytest.mark.parametrize(
    "host",
    [
        "localhost",
        "LOCALHOST",
        "127.0.0.1",
        "127.1.2.3",
        "::1",
        "0.0.0.0",
        "core-mosquitto",
        "homeassistant",
        "hassio",
        "a0d7b954-mosquitto.local.hass.io",
        "",
    ],
)
def test_unreachable(host: str) -> None:
    assert unreachable_from_device(host)


@pytest.mark.parametrize("host", ["192.168.0.62", "mqtt.home.lan", "fd00::62", "homeassistant.local"])
def test_reachable(host: str) -> None:
    assert not unreachable_from_device(host)


def test_device_broker_from_config() -> None:
    config = {
        "brokers": [
            {
                "brokerid": "home_assistant",
                "url": "mqtt://192.0.2.62/",
                "port": 1883,
                "username": "mqtt_user",
                "password": "pw",
            }
        ]
    }
    assert device_broker(config) == {
        "host": "192.0.2.62",
        "port": 1883,
        "username": "mqtt_user",
        "password": "pw",
    }


@pytest.mark.parametrize(
    ("url", "host"),
    [("mqtt://[fd00:0:0::62]/", "fd00::62"), ("mqtt://mqtt.home.lan./", "mqtt.home.lan")],
)
def test_device_broker_host_is_normalised(url: str, host: str) -> None:
    """The prefill must equal what the form stores, or the device's password is not kept."""
    assert device_broker({"brokers": [{"url": url}]})["host"] == host


@pytest.mark.parametrize("config", [{}, {"brokers": []}, {"brokers": [{"url": ""}]}])
def test_device_broker_missing(config: dict) -> None:
    assert device_broker(config) is None


@pytest.mark.parametrize(
    ("value", "host"),
    [
        ("192.0.2.62", "192.0.2.62"),
        (" mqtt.home.lan ", "mqtt.home.lan"),
        ("mqtt://192.0.2.62/", "192.0.2.62"),
        ("mqtt://mqtt.home.lan:1883", "mqtt.home.lan"),
        ("fd00::62", "fd00::62"),
        ("mqtt://[fd00::62]:1883/", "fd00::62"),
        ("mqtt.home.lan.", "mqtt.home.lan"),
        ("mqtt://mqtt.home.lan./", "mqtt.home.lan"),
        ("MQTT.Home.LAN", "mqtt.home.lan"),
        ("mqtt://MQTT.Home.LAN/", "mqtt.home.lan"),
        ("FD00::62", "fd00::62"),
    ],
)
def test_broker_host(value: str, host: str) -> None:
    assert broker_host(value) == host


@pytest.mark.parametrize(
    "value", ["", "mqtt://", "192.0.2.62/path", "my broker", "host:1883", "-bad.lan", "mqtt://[fd00::62", "."]
)
def test_broker_host_invalid(value: str) -> None:
    assert broker_host(value) is None
