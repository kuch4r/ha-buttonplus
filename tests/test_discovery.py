"""Bounded subnet scan: every address of the local networks, GET /config, keep Button+ answers."""

from ipaddress import ip_interface

import pytest
from aiohttp import ClientSession

from custom_components.buttonplus.discovery import MAX_SCAN_HOSTS, scan, scan_targets
from tests.common import load_device_config
from tests.fake_device import FakeDevice


def test_targets_are_the_other_hosts_of_each_network() -> None:
    targets = scan_targets([ip_interface("192.0.2.5/29")])
    assert targets == ["192.0.2.1", "192.0.2.2", "192.0.2.3", "192.0.2.4", "192.0.2.6"]


def test_overlapping_networks_are_scanned_once_without_any_own_address() -> None:
    targets = scan_targets([ip_interface("192.0.2.5/29"), ip_interface("192.0.2.6/30")])
    assert targets == ["192.0.2.1", "192.0.2.2", "192.0.2.3", "192.0.2.4"]


def test_networks_above_the_cap_are_skipped() -> None:
    assert MAX_SCAN_HOSTS == 1024
    assert scan_targets([ip_interface("10.0.0.1/16")]) == []
    assert len(scan_targets([ip_interface("10.0.0.1/22")])) == 1021


def test_loopback_and_ipv6_are_not_scanned() -> None:
    assert scan_targets([ip_interface("127.0.0.1/8"), ip_interface("fd00::1/64")]) == []


@pytest.fixture
async def session(socket_enabled):
    async with ClientSession() as session:
        yield session


async def test_scan_keeps_only_buttonplus_answers(session) -> None:
    other = load_device_config("reference_3.1.9-V2")
    other["info"] = {"name": "not a button"}
    async with FakeDevice(load_device_config("reference_3.1.9-V2")) as device, FakeDevice(other) as stranger:
        found = await scan(session, [device.host, stranger.host, "127.0.0.1:9"])
        assert list(found) == [device.host]
        assert found[device.host]["info"]["macid"] == "btn_918274"
