"""Pages and navigation. No Home Assistant imports.

The firmware does not switch pages itself (probe): a nav button press reaches HA, which
publishes the target page to `page/set`. Nav buttons are the two buttons next to the
screen, compiled on page 0 so they are there on every page.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from enum import IntEnum

from .layout import Layout
from .settings import DeviceSettings
from .topics import button_id

HOME_PAGE = 1  # device pages start at 1
NAV_PAGE = 0  # page 0 buttons and items show on every page


class Nav(IntEnum):
    PREVIOUS = -1
    NEXT = 1


def nav_buttons(layout: Layout) -> dict[str, Nav]:
    """buttonid -> direction: left display button pages back, right one forward."""
    if len(layout.display_buttons) < 2:
        return {}
    previous, following = layout.display_buttons[:2]
    return {button_id(previous, NAV_PAGE): Nav.PREVIOUS, button_id(following, NAV_PAGE): Nav.NEXT}


def pages(settings: DeviceSettings) -> tuple[int, ...]:
    """Device pages in navigation order; feature pages follow Home once they exist."""
    return (HOME_PAGE,)


def page_after(current: int | None, nav: Nav, order: tuple[int, ...]) -> int:
    """The page `nav` leads to from `current`, wrapping; Home if `current` is not a known page."""
    if current not in order:
        return HOME_PAGE
    return order[(order.index(current) + nav) % len(order)]


def return_home_at(last_activity: datetime, timeout: int) -> datetime | None:
    """When the device goes back Home without another press; never for timeout 0.

    Pass `last_activity` in UTC: aware local times add in wall time, off by an hour at DST.
    """
    return None if timeout == 0 else last_activity + timedelta(seconds=timeout)
