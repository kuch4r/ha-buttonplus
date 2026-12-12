"""Navigation: the two buttons next to the screen page previous/next on every page, wrapping."""

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.buttonplus.core.compiler import compile_config
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.navigation import (
    HOME_PAGE,
    NAV_PAGE,
    Nav,
    nav_buttons,
    page_after,
    pages,
    return_home_at,
)
from custom_components.buttonplus.core.settings import default_settings
from tests.common import load_device_config

BROKER = {"host": "192.0.2.62", "port": 1883, "username": "buttonplus", "password": "REDACTED"}
REFERENCE = load_device_config("reference_3.1.9-V2")
LAYOUT = parse_layout(REFERENCE["info"])
NO_DISPLAY = parse_layout({"connectors": [{"id": 0, "connector": 1, "type": 1}]})


def test_nav_buttons_are_the_display_buttons() -> None:
    assert nav_buttons(LAYOUT) == {"3-0": Nav.PREVIOUS, "4-0": Nav.NEXT}


def test_no_navigation_without_a_display() -> None:
    assert nav_buttons(NO_DISPLAY) == {}


def test_home_is_the_only_page_for_now() -> None:
    assert pages(default_settings()) == (HOME_PAGE,)


@pytest.mark.parametrize(
    ("current", "nav", "expected"),
    [
        (1, Nav.NEXT, 2),
        (3, Nav.NEXT, 1),
        (1, Nav.PREVIOUS, 3),
        (2, Nav.PREVIOUS, 1),
        (7, Nav.NEXT, HOME_PAGE),
        (None, Nav.PREVIOUS, HOME_PAGE),
    ],
)
def test_page_after_wraps(current, nav, expected) -> None:
    assert page_after(current, nav, (1, 2, 3)) == expected


def test_single_page_stays() -> None:
    assert page_after(1, Nav.NEXT, (1,)) == 1


def test_nav_buttons_compile_to_page_zero() -> None:
    buttons = compile_config(default_settings(), LAYOUT, REFERENCE, BROKER)["buttons"]
    placed = [(b["buttonid"], b["position"], b["page"]) for b in buttons]
    assert placed == [("3-0", 3, NAV_PAGE), ("4-0", 4, NAV_PAGE)]
    assert all(b["svg"].startswith("<svg") for b in buttons)
    assert all(b["topics"] == [] for b in buttons)


def test_no_nav_buttons_without_a_display() -> None:
    assert compile_config(default_settings(), NO_DISPLAY, REFERENCE, BROKER)["buttons"] == []


def test_inactivity_returns_home_after_the_timeout() -> None:
    now = datetime(2026, 12, 12, 7, 5, tzinfo=UTC)
    assert return_home_at(now, 30) == now + timedelta(seconds=30)


def test_inactivity_timeout_zero_never_returns_home() -> None:
    assert return_home_at(datetime(2026, 12, 12, 7, 5, tzinfo=UTC), 0) is None
