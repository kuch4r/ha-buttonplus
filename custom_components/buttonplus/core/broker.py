"""Broker settings as the device sees them."""

from __future__ import annotations

import ipaddress
import re
from typing import Any
from urllib.parse import urlsplit

# Names that only resolve inside Home Assistant's own network (OS add-ons, containers).
_INTERNAL_NAMES = {"localhost", "core-mosquitto", "homeassistant", "hassio"}
_HOSTNAME = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?)*$")


def broker_host(value: str) -> str | None:
    """The host part of what the user typed (a bare host or a pasted mqtt:// URL), lowercased, or None."""
    value = value.strip().lower()
    if "://" in value:
        try:
            value = urlsplit(value).hostname or ""
        except ValueError:
            return None
    value = value.removesuffix(".") if value != "." else value
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return value if _HOSTNAME.match(value) else None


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
    host = broker_host(url if "://" in url else f"mqtt://{url}")
    if not host:
        return None
    return {
        "host": host,
        "port": broker.get("port") or 1883,
        "username": broker.get("username") or "",
        "password": broker.get("password") or "",
    }


OWNED_BROKER_ID = "buttonplus_ha"
_DEFAULT_WSPORT = 9001
_PUBLIC_SUFFIX = "button.plus"


def _url_host(url: str) -> str | None:
    return broker_host(url if "://" in url else f"mqtt://{url}")


def owned_brokers(brokers: list[dict[str, Any]], broker: dict[str, Any]) -> list[dict[str, Any]]:
    """`brokers` with exactly one owned broker for `broker` (host/port/username/password).

    A broker already pointing at the same host and port is taken over (keeping its unknown
    fields) so the device does not connect twice. Others stay, all with HA discovery off,
    because this integration is the only source of entities.
    """
    host = broker_host(broker["host"]) or broker["host"]
    result: list[dict[str, Any]] = []
    taken: dict[str, Any] | None = None
    for existing in brokers:
        same = existing.get("brokerid") == OWNED_BROKER_ID or (
            _url_host(existing.get("url") or "") == host and existing.get("port", 1883) == broker["port"]
        )
        if same:
            taken = taken or existing
        else:
            result.append({**existing, "hassdiscovery": False})
    url_host = f"[{host}]" if ":" in host else host
    result.append(
        {
            **(taken or {}),
            "brokerid": OWNED_BROKER_ID,
            "url": f"mqtt://{url_host}/",
            "port": broker["port"],
            "wsport": (taken or {}).get("wsport", _DEFAULT_WSPORT),
            "username": broker.get("username", ""),
            "password": broker.get("password", ""),
            "defaultschema": True,
            "defaultschemalocalstate": True,
            "hassdiscovery": False,
        }
    )
    return result


def broker_warnings(config: dict[str, Any]) -> list[str]:
    """Problems with a compiled config's brokers: `public_broker` if the Button+ cloud broker is kept."""
    hosts = [_url_host(b.get("url") or "") or "" for b in config.get("brokers") or []]
    public = any(h == _PUBLIC_SUFFIX or h.endswith(f".{_PUBLIC_SUFFIX}") for h in hosts)
    return ["public_broker"] if public else []
