"""Broker address checks: the device needs an address it can reach, not HA's internal one."""

import pytest

from custom_components.buttonplus.core.broker import device_broker, unreachable_from_device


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


@pytest.mark.parametrize("config", [{}, {"brokers": []}, {"brokers": [{"url": ""}]}])
def test_device_broker_missing(config: dict) -> None:
    assert device_broker(config) is None
