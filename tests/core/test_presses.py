"""Press pipeline: the first stage that matches consumes the press."""

import pytest

from custom_components.buttonplus.core.actions import Acknowledge, SetPage, Wake
from custom_components.buttonplus.core.navigation import Nav
from custom_components.buttonplus.core.presses import Gestures, PressInput, route
from custom_components.buttonplus.core.topics import Press

NAV = {"3-0": Nav.PREVIOUS, "4-0": Nav.NEXT}
ORDER = (1, 2, 3)


def _press(button: str = "4-0", event: Press = Press.CLICK, **kw) -> PressInput:
    return PressInput(button=button, event=event, page=1, nav=NAV, order=ORDER, **kw)


def test_nav_press_sets_the_next_page() -> None:
    assert route(_press("4-0")) == [SetPage(2)]
    assert route(_press("3-0")) == [SetPage(3)]


def test_wake_comes_first_and_consumes_the_press() -> None:
    assert route(_press(screen_off=True, pending_ack="rule-1")) == [Wake()]


def test_acknowledge_comes_before_navigation() -> None:
    assert route(_press(pending_ack="rule-1")) == [Acknowledge("rule-1")]


def test_other_buttons_have_no_action_yet() -> None:
    """Feature actions come with the features."""
    assert route(_press("5-1")) == []


@pytest.mark.parametrize("event", [Press.RELEASE, Press.SHORT, Press.LONG])
def test_only_click_acts(event: Press) -> None:
    """A long press sends click, then repeated longpress: acting on more would repeat it."""
    assert route(_press(event=event, screen_off=True)) == []


def test_short_press_is_one_press_event() -> None:
    gestures = Gestures()
    events = [gestures.event(p) for p in (Press.CLICK, Press.RELEASE, Press.SHORT)]
    assert events == [None, None, "press"]


def test_long_press_is_one_long_press_event_however_long_it_is_held() -> None:
    gestures = Gestures()
    held = (Press.CLICK, Press.LONG, Press.LONG, Press.LONG, Press.RELEASE)
    assert [gestures.event(p) for p in held] == [None, "long_press", None, None, None]
    assert [gestures.event(p) for p in held] == [None, "long_press", None, None, None]
