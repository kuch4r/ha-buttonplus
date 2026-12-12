"""Find Button+ devices by asking every address of the local networks for /config.

The firmware is not known to announce itself (mDNS/DHCP), and MQTT carries the device name but
not its address, so a bounded scan is the automatic option.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from ipaddress import IPv4Interface, IPv6Interface, ip_interface
from typing import Any

from aiohttp import ClientSession, ClientTimeout
from homeassistant.components import network
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .device_client import DeviceClient, DeviceError

MAX_SCAN_HOSTS = 1024
SCAN_TIMEOUT = ClientTimeout(total=2)
SCAN_CONCURRENCY = 64


def scan_targets(interfaces: Iterable[IPv4Interface | IPv6Interface]) -> list[str]:
    """Every other host address of HA's IPv4 networks no larger than MAX_SCAN_HOSTS."""
    own = {str(i.ip) for i in interfaces}
    targets: dict[str, None] = {}
    for interface in interfaces:
        network = interface.network
        if network.version != 4 or network.is_loopback or network.num_addresses > MAX_SCAN_HOSTS:
            continue
        for address in network.hosts():
            if str(address) not in own:
                targets[str(address)] = None
    return list(targets)


async def scan(session: ClientSession, hosts: Iterable[str]) -> dict[str, dict[str, Any]]:
    """host -> full config, for every host that answers as a Button+ device."""
    semaphore = asyncio.Semaphore(SCAN_CONCURRENCY)

    async def probe(host: str) -> tuple[str, dict[str, Any] | None]:
        async with semaphore:
            try:
                return host, await DeviceClient(session, host, SCAN_TIMEOUT).get_config()
            except DeviceError:
                return host, None

    results = await asyncio.gather(*(probe(host) for host in hosts))
    return {host: config for host, config in results if config is not None}


async def async_scan_network(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    """Scan the IPv4 networks of HA's enabled network adapters."""
    interfaces = [
        ip_interface(f"{address['address']}/{address['network_prefix']}")
        for adapter in await network.async_get_adapters(hass)
        if adapter["enabled"]
        for address in adapter["ipv4"]
    ]
    return await scan(async_get_clientsession(hass), scan_targets(interfaces))
