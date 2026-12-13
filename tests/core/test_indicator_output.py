"""Indicator output: LED colour on the chosen sides, an off colour, the button label; compiled buttons."""

import pytest

from custom_components.buttonplus.core.compiler import Problem, buttons, validate
from custom_components.buttonplus.core.inputs import EntityState, Inputs
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.preview import page_model
from custom_components.buttonplus.core.render import render
from custom_components.buttonplus.core.settings import (
    Condition,
    DeviceSettings,
    HomeSettings,
    Indicator,
    SettingsError,
    default_settings,
)
from custom_components.buttonplus.core.topics import Topics
from tests.common import load_device_config

LAYOUT = parse_layout(load_device_config("reference_3.1.9-V2")["info"])  # buttons 3-8; 3 and 4 page
TOPICS = Topics("btn_kitchen")
HEATING = Condition("equals", "climate.home", "hvac_action", "heating")
FRONT, WALL = TOPICS.led_rgb_set("5-1", "front"), TOPICS.led_rgb_set("5-1", "wall")
LABEL = TOPICS.button_label_set("5-1")


def _settings(*indicators: Indicator) -> DeviceSettings:
    default = default_settings()
    return DeviceSettings(general=default.general, home=HomeSettings(indicators=indicators))


def _inputs(action: str = "heating", **attributes) -> Inputs:
    return Inputs(states={"climate.home": EntityState("heat", {"hvac_action": action, **attributes})})


def _output(settings: DeviceSettings, inputs: Inputs) -> dict[str, str]:
    from datetime import UTC, datetime

    return render(settings, LAYOUT, TOPICS, datetime(2026, 12, 12, 7, 5, tzinfo=UTC), inputs).desired


def _colours(settings: DeviceSettings, inputs: Inputs) -> dict[str, str]:
    return {topic: payload for topic, payload in _output(settings, inputs).items() if topic in (FRONT, WALL)}


def test_on_lights_both_sides_in_the_colour() -> None:
    settings = _settings(Indicator(5, HEATING, color=0xFF8000))
    assert _colours(settings, _inputs()) == {FRONT: "#FF8000", WALL: "#FF8000"}


def test_off_is_dark_without_an_off_colour() -> None:
    assert _colours(_settings(Indicator(5, HEATING)), _inputs("idle")) == {FRONT: "#000000", WALL: "#000000"}


def test_off_shows_the_off_colour() -> None:
    settings = _settings(Indicator(5, HEATING, off_color=0x002040))
    assert _colours(settings, _inputs("idle")) == {FRONT: "#002040", WALL: "#002040"}


def test_only_the_chosen_side_is_driven() -> None:
    settings = _settings(Indicator(5, HEATING, color=0x0000FF, sides=("wall",)))
    assert _colours(settings, _inputs()) == {FRONT: "#000000", WALL: "#0000FF"}


def test_a_lit_led_is_turned_on_and_a_dark_one_off() -> None:
    output = _output(_settings(Indicator(5, HEATING, sides=("front",))), _inputs())
    assert output[TOPICS.led_on_set("5-1", "front")] == "1"
    assert output[TOPICS.led_on_set("5-1", "wall")] == "0"


def test_the_navigation_leds_are_driven_off() -> None:
    """So no old retained message keeps them lit."""
    output = _output(_settings(Indicator(5, HEATING)), _inputs())
    for side in ("front", "wall"):
        assert output[TOPICS.led_rgb_set("3-0", side)] == "#000000"
        assert output[TOPICS.led_on_set("4-0", side)] == "0"


def test_a_static_label_is_sent_and_compiled_transliterated() -> None:
    settings = _settings(Indicator(5, HEATING, label="Łazienka"))
    assert _output(settings, _inputs())[LABEL] == "Lazienka"
    assert [b["label"] for b in buttons(settings, LAYOUT) if b["buttonid"] == "5-1"] == ["Lazienka"]


@pytest.mark.parametrize(
    ("attribute", "inputs", "shown"),
    [
        ("", _inputs(), "heat"),
        ("current_temperature", _inputs(current_temperature=21.5), "21.5"),
        ("current_temperature", _inputs(), "--"),
        ("", Inputs(), "--"),
    ],
)
def test_an_entity_label_shows_its_value(attribute, inputs, shown) -> None:
    settings = _settings(Indicator(5, HEATING, label_entity="climate.home", label_attribute=attribute))
    assert _output(settings, inputs)[LABEL] == shown
    assert [b["label"] for b in buttons(settings, LAYOUT) if b["buttonid"] == "5-1"] == [""]


def test_no_label_is_not_sent() -> None:
    assert LABEL not in _output(_settings(Indicator(5, HEATING)), _inputs())


def test_indicator_buttons_are_compiled_on_home() -> None:
    settings = _settings(Indicator(5, HEATING), Indicator(8, HEATING))
    assert [(b["buttonid"], b["page"]) for b in buttons(settings, LAYOUT)] == [
        ("3-0", 0),
        ("4-0", 0),
        ("5-1", 1),
        ("8-1", 1),
    ]


@pytest.mark.parametrize("button", [1, 3])
def test_indicators_on_missing_or_navigation_buttons_are_left_out(button) -> None:
    settings = _settings(Indicator(button, HEATING))
    assert [b["buttonid"] for b in buttons(settings, LAYOUT)] == ["3-0", "4-0"]
    assert {topic.split("/")[3] for topic in _output(settings, _inputs())} == {"3-0", "4-0"}
    assert set(_output(settings, _inputs()).values()) == {"#000000", "0"}


def test_an_undrawable_label_is_a_problem() -> None:
    assert validate(_settings(Indicator(5, HEATING, label="Hot 🔥")), LAYOUT) == [
        Problem("indicator_label_undrawable", "home/indicator/5")
    ]


def test_an_unused_static_label_is_not_checked() -> None:
    settings = _settings(Indicator(5, HEATING, label="Hot 🔥", label_entity="climate.home"))
    assert validate(settings, LAYOUT) == []


def test_the_preview_shows_label_and_led_colours() -> None:
    from datetime import UTC, datetime

    settings = _settings(Indicator(5, HEATING, sides=("front",), label_entity="climate.home"))
    model, _ = page_model(settings, LAYOUT, datetime(2026, 12, 12, tzinfo=UTC), _inputs())
    by_id = {b["buttonid"]: b for b in model["buttons"]}
    assert by_id["5-1"]["label"] == "heat"
    assert by_id["5-1"]["leds"] == {"front": "#FF8000", "wall": "#000000"}
    assert by_id["3-0"]["leds"] == {"front": "#000000", "wall": "#000000"}


def test_indicator_output_round_trips_through_dict() -> None:
    indicator = Indicator(
        5, HEATING, 0x00FF00, ("wall",), 0x101010, "Heat", "climate.home", "current_temperature"
    )
    settings = _settings(indicator)
    assert DeviceSettings.from_dict(settings.to_dict()) == settings
    assert settings.to_dict()["home"]["indicators"][0]["color"] == "#00FF00"


@pytest.mark.parametrize(
    "change",
    [
        {"color": "orange"},
        {"color": "#FF80"},
        {"color": 0xFF8000},
        {"off_color": "#GG0000"},
        {"sides": []},
        {"sides": ["front", "front"]},
        {"sides": ["top"]},
        {"label": 5},
        {"label_entity": None},
    ],
)
def test_malformed_output_settings_are_refused(change) -> None:
    data = _settings(Indicator(5, HEATING)).to_dict()
    data["home"]["indicators"][0] |= change
    with pytest.raises(SettingsError):
        DeviceSettings.from_dict(data)


def test_older_indicators_get_the_defaults() -> None:
    data = default_settings().to_dict()
    data["home"]["indicators"] = [{"button": 5, "condition": HEATING.to_dict()}]
    indicator = DeviceSettings.from_dict(data).home.indicators[0]
    assert (indicator.color, indicator.sides, indicator.off_color, indicator.label) == (
        0xFF8000,
        ("front", "wall"),
        None,
        "",
    )


def test_a_label_entity_is_required() -> None:
    from custom_components.buttonplus.core.compiler import requirements

    settings = _settings(Indicator(5, HEATING, label_entity="sensor.outdoor"))
    assert requirements(settings).entities == {"climate.home", "sensor.outdoor"}
