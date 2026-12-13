"""Static texts are checked against the device fonts; what cannot be drawn is transliterated or reported."""

import pytest

from custom_components.buttonplus.core.compiler import Problem, display_items, validate
from custom_components.buttonplus.core.glyphs import LARGE, LARGE_FONT_FROM, SMALL, charset, drawable
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.settings import DeviceSettings, HomeSettings, Widget, default_settings
from tests.common import load_device_config

LAYOUT = parse_layout(load_device_config("reference_3.1.9-V2")["info"])


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Kitchen 21.5 %", "Kitchen 21.5 %"),
        ("Temperatur °C, Größe", "Temperatur C, Größe"),
        ("21.5 °F", "21.5 F"),
        ("Łódź, żółw, Kraków", "Lodz, zolw, Krakow"),
        ("Señor – “quoted”…", 'Senor - "quoted"...'),
        ("m²", "m2"),
        ("µg/m³", "ug/m³"),
        ("Cafe\u0301, Zo\u0301\u0142w, q\u0301", "Café, Zolw, q"),
    ],
)
def test_small_font_text_is_kept_or_transliterated(text: str, expected: str) -> None:
    assert drawable(text) == (expected, "")


def test_the_degree_sign_is_left_out_without_a_warning() -> None:
    """The device draws no degree sign, at any font size (seen on the real device)."""
    assert "°" not in SMALL and "°" not in LARGE
    assert drawable("°") == ("", "")
    assert drawable("21 ℃ 70 ℉") == ("21 C 70 F", "")
    assert drawable("℃", LARGE) == ("C", "")


def test_characters_without_a_transliteration_are_dropped_and_reported() -> None:
    assert drawable("🔥 Hot ☀") == (" Hot ", "🔥☀")


def test_large_fonts_draw_far_fewer_characters() -> None:
    assert charset(LARGE_FONT_FROM - 1) is SMALL and charset(LARGE_FONT_FROM) is LARGE
    assert drawable("21:05 PM °C", LARGE) == ("21:05 PM C", "")
    assert drawable("kWh", LARGE) == ("", "kWh")


def _settings(**options) -> DeviceSettings:
    widget = Widget(id="w", source="entity", x=0, y=50, width=50, fontsize=3, align="left", options=options)
    return DeviceSettings(general=default_settings().general, home=HomeSettings(widgets=(widget,)))


def test_compiled_label_and_unit_are_transliterated() -> None:
    settings = _settings(entity="sensor.t", label="Łazienka", unit="°C")
    item = display_items(settings, LAYOUT)[0]
    assert (item["label"], item["unit"]) == ("Lazienka", "C")
    assert validate(settings, LAYOUT) == []


@pytest.mark.parametrize("options", [{"label": "Hot 🔥"}, {"unit": "☀"}])
def test_undrawable_static_text_is_a_problem(options: dict) -> None:
    assert validate(_settings(entity="sensor.t", **options), LAYOUT) == [Problem("undrawable_text", "home/w")]


def test_a_unit_is_checked_at_the_item_font_size() -> None:
    settings = _settings(entity="sensor.p", unit="kWh")
    big = DeviceSettings(
        general=settings.general,
        home=HomeSettings(
            widgets=(Widget(**{**settings.home.widgets[0].__dict__, "fontsize": LARGE_FONT_FROM}),)
        ),
    )
    assert validate(settings, LAYOUT) == []
    assert validate(big, LAYOUT) == [Problem("undrawable_text", "home/w")]
