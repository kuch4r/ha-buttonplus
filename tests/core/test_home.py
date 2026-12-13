"""Home widgets: options are typed, geometry is checked, the starter layout compiles to a golden file."""

import json

import pytest

from custom_components.buttonplus.core.compiler import Problem, compile_config, validate
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.settings import (
    DeviceSettings,
    HomeSettings,
    SettingsError,
    Widget,
    default_settings,
)
from tests.common import FIXTURES, load_device_config

BROKER = {"host": "192.0.2.62", "port": 1883, "username": "buttonplus", "password": "REDACTED"}
REFERENCE = load_device_config("reference_3.1.9-V2")
LAYOUT = parse_layout(REFERENCE["info"])


def _home(*widgets: Widget) -> DeviceSettings:
    return DeviceSettings(general=default_settings().general, home=HomeSettings(widgets=widgets))


def _widget(wid: str, **changes) -> Widget:
    fields = {"id": wid, "source": "entity", "x": 0, "y": 50, "width": 50, "fontsize": 3, "align": "left"}
    return Widget(**{**fields, **changes})


def _clock_and_four_values() -> DeviceSettings:
    values = [
        ("temp", "Temp", "sensor.kitchen_temperature", "°C", 1),
        ("hum", "Humidity", "sensor.kitchen_humidity", "%", 0),
        ("co2", "CO2", "sensor.kitchen_co2", "ppm", 0),
        ("pm25", "PM2.5", "sensor.kitchen_pm25", "µg/m³", 0),
    ]
    return _home(
        Widget(id="clock", source="clock", x=0, y=0, width=100, fontsize=5, align="center"),
        *(
            _widget(
                wid,
                x=25 * i,
                y=60,
                width=25,
                align="center",
                options={"entity": e, "label": lb, "unit": u, "round": r},
            )
            for i, (wid, lb, e, u, r) in enumerate(values)
        ),
    )


def test_clock_and_four_values_golden() -> None:
    settings = _clock_and_four_values()
    assert validate(settings, LAYOUT) == []
    golden = json.loads((FIXTURES / "golden" / "home_widgets.json").read_text(encoding="utf-8"))
    assert compile_config(settings, LAYOUT, REFERENCE, BROKER)["displayitems"] == golden


def test_the_reference_device_layout_stacks_without_overlap() -> None:
    clock = Widget(id="clock", source="clock", x=0, y=0, width=100, fontsize=5, align="center")
    assert validate(_home(clock, _widget("a", fontsize=4), _widget("b", x=50, fontsize=4)), LAYOUT) == []


@pytest.mark.parametrize(
    "widget",
    [_widget("w", x=60, width=50), _widget("w", y=80, fontsize=3), _widget("w", y=0, fontsize=10, width=10)],
)
def test_a_widget_past_an_edge_is_reported(widget: Widget) -> None:
    expected = [] if widget.fontsize == 10 else [Problem("widget_overflow", "home/w")]
    assert validate(_home(widget), LAYOUT) == expected


@pytest.mark.parametrize(
    ("second", "overlap"),
    [
        (_widget("b", x=50), False),  # side by side
        (_widget("b", y=80, fontsize=2), False),  # directly below: 50 + 3 * 10 = 80
        (_widget("b", x=40), True),
        (_widget("b", y=70, fontsize=2), True),
        (_widget("b", x=10, y=60, width=20, fontsize=1), True),  # inside
    ],
)
def test_overlapping_widgets_are_reported_on_the_later_one(second: Widget, overlap: bool) -> None:
    problems = validate(_home(_widget("a"), second), LAYOUT)
    assert problems == ([Problem("widget_overlap", "home/b")] if overlap else [])


@pytest.mark.parametrize(
    "options",
    [{"label": 5}, {"unit": None}, {"round": -1}, {"round": True}, {"round": "1"}],
)
def test_malformed_widget_options_are_refused(options: dict) -> None:
    data = _widget("w").to_dict() | {"options": options}
    with pytest.raises(SettingsError):
        Widget.from_dict(data)


def test_any_non_negative_rounding_saved_earlier_still_loads() -> None:
    assert Widget.from_dict(_widget("w").to_dict() | {"options": {"round": 7}}).options == {"round": 7}


def test_empty_label_unit_and_no_rounding_are_allowed() -> None:
    data = _widget("w").to_dict() | {"options": {"label": "", "unit": "", "round": None}}
    assert Widget.from_dict(data).options == {"label": "", "unit": "", "round": None}


def test_template_widgets_require_their_template() -> None:
    from custom_components.buttonplus.core.compiler import requirements

    settings = _home(
        _widget("t", source="template", options={"template": " {{ 1 }}\n"}),
        _widget("e", source="entity", y=0, options={"entity": "sensor.x"}),
        _widget("w", source="weather", y=20, options={"entity": "weather.home"}),
    )
    result = requirements(settings)
    assert result.templates == {"{{ 1 }}"}
    assert result.entities == {"sensor.x", "weather.home"}


def test_a_template_must_be_text() -> None:
    with pytest.raises(SettingsError, match="template"):
        Widget.from_dict({**_widget("t", source="template").to_dict(), "options": {"template": 1}})


def test_a_forecast_widget_requires_the_forecast() -> None:
    from custom_components.buttonplus.core.compiler import requirements

    settings = _home(
        _widget("f", source="weather", options={"entity": "weather.home", "show": "forecast"}),
        _widget("c", source="weather", y=20, options={"entity": "weather.other"}),
    )
    assert requirements(settings).forecasts == {"weather.home"}


def test_weather_show_must_be_a_known_choice() -> None:
    with pytest.raises(SettingsError):
        Widget.from_dict({**_widget("w", source="weather").to_dict(), "options": {"show": "rain"}})


@pytest.mark.parametrize(("fontsize", "problems"), [(4, []), (5, ["forecast_undrawable"])])
def test_a_forecast_needs_a_font_with_letters(fontsize: int, problems: list[str]) -> None:
    widget = _widget("f", source="weather", options={"entity": "weather.home", "show": "forecast"})
    widget = Widget.from_dict(widget.to_dict() | {"fontsize": fontsize})
    assert [p.code for p in validate(_home(widget), LAYOUT) if p.code.startswith("forecast")] == problems
