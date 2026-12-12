"""Broker settings as the device sees them."""

from __future__ import annotations

import ipaddress
from typing import Any
from urllib.parse import urlsplit

# Names that only resolve inside Home Assistant's own network (OS add-ons, containers).
_INTERNAL_NAMES = {"localhost", "core-mosquitto", "homeassistant", "hassio"}


def unreachable_from_device(host: str) -> bool:
    """True for addresses that work for HA but cannot work for a device on the LAN."""
    host = host.strip().lower()
    if not host or host in _INTERNAL_NAMES or host.endswith(".local.hass.io"):
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or address.is_unspecified


def device_broker(config: dict[str, Any]) -> dict[str, Any] | None:
    """The first broker configured on the device, as host/port/username/password, if any."""
    brokers = config.get("brokers") or []
    if not brokers:
        return None
    broker = brokers[0]
    url = broker.get("url") or ""
    host = urlsplit(url if "://" in url else f"mqtt://{url}").hostname
    if not host:
        return None
    return {
        "host": host,
        "port": broker.get("port") or 1883,
        "username": broker.get("username") or "",
        "password": broker.get("password") or "",
    }
