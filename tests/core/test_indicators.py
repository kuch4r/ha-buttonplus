"""Indicator conditions: a truth table over on / equals / above-below / template, and their settings."""

import pytest

from custom_components.buttonplus.core.compiler import Problem, requirements, validate
from custom_components.buttonplus.core.indicators import is_on
from custom_components.buttonplus.core.inputs import EntityState, Inputs
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.settings import (
    Condition,
    DeviceSettings,
    HomeSettings,
    Indicator,
    Navigation,
    SettingsError,
    default_settings,
)
from tests.common import load_device_config

LAYOUT = parse_layout(load_device_config("reference_3.1.9-V2")["info"])  # buttons 3-8; 3 and 4 page


def _inputs(state: str | None = None, **attributes) -> Inputs:
    return Inputs(states={} if state is None else {"climate.home": EntityState(state, attributes)})


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ("on", True),
        ("open", True),
        ("home", True),
        ("playing", True),
        ("unlocked", True),
        ("ON", True),
        ("off", False),
        ("closed", False),
        ("not_home", False),
        ("unavailable", False),
        ("unknown", False),
        (None, False),
    ],
)
def test_on(state, expected) -> None:
    assert is_on(Condition("on", "climate.home"), _inputs(state)) is expected


@pytest.mark.parametrize(("value", "expected"), [(True, True), (False, False), ("on", True), (None, False)])
def test_on_reads_an_attribute(value, expected) -> None:
    inputs = _inputs("unavailable", **({} if value is None else {"boost": value}))
    assert is_on(Condition("on", "climate.home", attribute="boost"), inputs) is expected


@pytest.mark.parametrize(
    ("state", "attributes", "condition", "expected"),
    [
        ("heat", {}, Condition("equals", "climate.home", value="heat"), True),
        ("Heat", {}, Condition("equals", "climate.home", value="heat"), False),
        ("off", {}, Condition("equals", "climate.home", value="heat"), False),
        (
            "heat",
            {"hvac_action": "heating"},
            Condition("equals", "climate.home", "hvac_action", "heating"),
            True,
        ),
        (
            "heat",
            {"hvac_action": "idle"},
            Condition("equals", "climate.home", "hvac_action", "heating"),
            False,
        ),
        ("heat", {"preset": 2}, Condition("equals", "climate.home", "preset", "2"), True),
        ("unavailable", {}, Condition("equals", "climate.home", value="unavailable"), False),
    ],
)
def test_equals(state, attributes, condition, expected) -> None:
    assert is_on(condition, _inputs(state, **attributes)) is expected


@pytest.mark.parametrize(
    ("state", "kind", "threshold", "expected"),
    [
        ("1001", "above", 1000, True),
        ("1000", "above", 1000, False),
        ("999.5", "below", 1000, True),
        ("1000", "below", 1000, False),
        ("-3", "below", 0.5, True),
        ("high", "above", 1000, False),
        ("unavailable", "below", 1000, False),
        ("nan", "above", 0, False),
    ],
)
def test_above_and_below(state, kind, threshold, expected) -> None:
    assert is_on(Condition(kind, "climate.home", value=threshold), _inputs(state)) is expected


@pytest.mark.parametrize(("value", "expected"), [(21.5, True), (20, False), (True, False), ("21", True)])
def test_above_reads_an_attribute(value, expected) -> None:
    condition = Condition("above", "climate.home", "current_temperature", 20.5)
    assert is_on(condition, _inputs("heat", current_temperature=value)) is expected


TEMPLATE = "{{ is_state('climate.home', 'heat') }}"


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        ("True", True),
        ("true", True),
        ("yes", True),
        ("on", True),
        ("1", True),
        ("2.5", True),
        (" true\n", True),
        ("False", False),
        ("0", False),
        ("0.0", False),
        ("", False),
        ("nan", False),
        ("heating", False),
        (None, False),
    ],
)
def test_template(result, expected) -> None:
    inputs = Inputs(templates={} if result is None else {TEMPLATE: result})
    assert is_on(Condition("template", template=TEMPLATE), inputs) is expected


def test_a_failing_template_is_off() -> None:
    inputs = Inputs(template_errors={TEMPLATE: "boom"})
    assert is_on(Condition("template", template=f" {TEMPLATE}\n"), inputs) is False


def _settings(*indicators: Indicator, navigation: Navigation | None = None) -> DeviceSettings:
    default = default_settings()
    general = default.general if navigation is None else type(default.general)(navigation=navigation)
    return DeviceSettings(
        general=general, home=HomeSettings(widgets=default.home.widgets, indicators=indicators)
    )


HEATING = Indicator(5, Condition("equals", "climate.home", "hvac_action", "heating"))
WINDOW = Indicator(6, Condition("template", template=f"{TEMPLATE}\n"))


def test_indicators_require_their_entities_and_templates() -> None:
    result = requirements(_settings(HEATING, WINDOW))
    assert result.entities == {"climate.home"}
    assert result.templates == {TEMPLATE}


def test_indicators_round_trip_through_dict() -> None:
    settings = _settings(HEATING, WINDOW, Indicator(7, Condition("on", "light.hall")))
    assert DeviceSettings.from_dict(settings.to_dict()) == settings


def test_settings_without_indicators_still_load() -> None:
    data = default_settings().to_dict()
    del data["home"]["indicators"]
    assert DeviceSettings.from_dict(data) == default_settings()


@pytest.mark.parametrize(
    "condition",
    [
        {"kind": "blink", "entity": "light.hall"},
        {"kind": "on"},
        {"kind": "on", "entity": "light.hall", "attribute": 3},
        {"kind": "equals", "entity": "climate.home", "value": 3},
        {"kind": "above", "entity": "sensor.co2", "value": "1000"},
        {"kind": "below", "entity": "sensor.co2", "value": True},
        {"kind": "below", "entity": "sensor.co2", "value": float("inf")},
        {"kind": "template", "template": ""},
    ],
)
def test_malformed_conditions_are_refused(condition) -> None:
    data = default_settings().to_dict()
    data["home"]["indicators"] = [{"button": 5, "condition": condition}]
    with pytest.raises(SettingsError):
        DeviceSettings.from_dict(data)


def test_one_indicator_per_button() -> None:
    data = _settings(HEATING).to_dict()
    data["home"]["indicators"] *= 2
    with pytest.raises(SettingsError, match="one indicator"):
        DeviceSettings.from_dict(data)


def test_an_indicator_on_a_button_the_device_lacks_is_a_problem() -> None:
    assert validate(_settings(Indicator(1, HEATING.condition)), LAYOUT) == [
        Problem("indicator_button_missing", "home/indicator/1")
    ]


def test_an_indicator_on_a_navigation_button_is_a_problem() -> None:
    assert validate(_settings(HEATING, Indicator(3, HEATING.condition)), LAYOUT) == [
        Problem("indicator_on_navigation", "home/indicator/3")
    ]
    moved = Navigation(previous=5, next=6)
    assert validate(_settings(HEATING, Indicator(3, HEATING.condition), navigation=moved), LAYOUT) == [
        Problem("indicator_on_navigation", "home/indicator/5")
    ]
