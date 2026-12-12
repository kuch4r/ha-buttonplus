"""The probe captures from the real device: what 3.1.9-V2 publishes, pinned as facts the code relies on."""

import ipaddress
import re

import pytest

from .common import FIXTURES, load_capture

SCENARIOS = sorted(p.stem for p in (FIXTURES / "device" / "captures" / "3.1.9-V2").glob("*.jsonl"))
BASE = "buttonplus/btn_kitchen"


def _events(scenario: str, button: str) -> list[str]:
    return [
        m["payload"].split('"')[3]
        for m in load_capture(scenario)
        if m["topic"] == f"{BASE}/button/{button}/pushbutton"
    ]


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_capture_holds_no_private_address_or_foreign_device(scenario: str) -> None:
    for message in load_capture(scenario):
        assert message["topic"].startswith((f"{BASE}/", "homeassistant/"))
        for address in re.findall(r"\b\d+\.\d+\.\d+\.\d+\b", message["payload"]):
            assert not ipaddress.ip_address(address).is_private or address.startswith("192.0.2.")


def test_short_press_is_click_release_shortpress() -> None:
    assert _events("short_press", "4-0") == ["click", "release", "shortpress"]


@pytest.mark.parametrize("scenario", ["long_press", "hold"])
def test_long_press_repeats_longpress_and_has_no_shortpress(scenario: str) -> None:
    events = _events(scenario, "6-1")
    assert events[0] == "click"
    assert events[-1] == "release"
    assert set(events[1:-1]) == {"longpress"}


def test_page_state_follows_page_set() -> None:
    topics = [m["topic"] for m in load_capture("page_button") if "/page/" in m["topic"]]
    assert topics == [f"{BASE}/page/set", f"{BASE}/page/state"] * 4


def test_no_availability_topic_at_boot() -> None:
    assert not [m for m in load_capture("reboot") if re.search(r"/(status|availability|lwt)$", m["topic"])]
