"""Clock widget: presets or strftime formats, checked for seconds and for the font's glyphs."""

from datetime import UTC, datetime

import pytest

from custom_components.buttonplus.core.compiler import Problem, validate
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.render import render
from custom_components.buttonplus.core.settings import DeviceSettings, HomeSettings, Widget, default_settings
from custom_components.buttonplus.core.topics import Topics
from tests.common import load_device_config, without_leds

LAYOUT = parse_layout(load_device_config("reference_3.1.9-V2")["info"])
TOPICS = Topics("btn_kitchen")
VALUE = TOPICS.item_value_set("0")
EVENING = datetime(2026, 12, 12, 19, 5, 42, tzinfo=UTC)  # a Saturday


def _clock(fontsize: int = 3, **options) -> DeviceSettings:
    widget = Widget(
        id="clock", source="clock", x=0, y=0, width=100, fontsize=fontsize, align="left", options=options
    )
    return DeviceSettings(general=default_settings().general, home=HomeSettings(widgets=(widget,)))


@pytest.mark.parametrize(
    ("fmt", "shown"),
    [
        (None, "19:05"),
        ("time", "19:05"),
        ("time_12h", "07:05 PM"),
        ("date", "12.12.2026"),
        ("weekday", "Saturday"),
        ("%a %d %b", "Sat 12 Dec"),
    ],
)
def test_formats(fmt: str | None, shown: str) -> None:
    settings = _clock() if fmt is None else _clock(format=fmt)
    assert without_leds(render(settings, LAYOUT, TOPICS, EVENING).desired) == {VALUE: shown}


@pytest.mark.parametrize("fmt", ["%H:%M:%S", "%T", "%X", "%c", "%r", "%s", "%-S", "%02S", "%OS", "%_3S"])
def test_seconds_are_reported(fmt: str) -> None:
    assert Problem("clock_seconds", "home/clock") in validate(_clock(format=fmt), LAYOUT)


@pytest.mark.parametrize("fmt", ["time", "time_12h", "date", "%H.%M"])
def test_minute_formats_are_fine(fmt: str) -> None:
    assert validate(_clock(fontsize=5, format=fmt), LAYOUT) == []


def test_an_escaped_percent_is_not_a_directive() -> None:
    assert validate(_clock(format="%H:%M %%S"), LAYOUT) == []


@pytest.mark.parametrize("fmt", ["weekday", "%a %d", "%d %b", "%H:%M %Z", "%H:%M %z"])
def test_names_cannot_be_drawn_in_the_large_font(fmt: str) -> None:
    assert validate(_clock(fontsize=5, format=fmt), LAYOUT) == [Problem("clock_undrawable", "home/clock")]
    assert validate(_clock(fontsize=4, format=fmt), LAYOUT) == []


def test_default_settings_are_valid() -> None:
    assert validate(default_settings(), LAYOUT) == []


def test_characters_with_a_plain_form_are_sent_transliterated() -> None:
    settings = _clock(fontsize=5, format="%H\u2013%M")  # en dash
    assert validate(settings, LAYOUT) == []
    assert without_leds(render(settings, LAYOUT, TOPICS, EVENING).desired) == {VALUE: "19-05"}
