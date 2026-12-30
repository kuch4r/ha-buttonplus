"""Indicator press actions: toggle, run a script or scene, jump to a page."""

import pytest

from custom_components.buttonplus.core.actions import Acknowledge, CallService, SetPage, Wake
from custom_components.buttonplus.core.compiler import Problem, buttons, requirements, validate
from custom_components.buttonplus.core.indicators import led_layers
from custom_components.buttonplus.core.inputs import Inputs
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.navigation import nav_buttons
from custom_components.buttonplus.core.presses import PressInput, feature_actions, route
from custom_components.buttonplus.core.settings import (
    Condition,
    DeviceSettings,
    HomeSettings,
    Indicator,
    PressAction,
    SettingsError,
    default_settings,
)
from custom_components.buttonplus.core.topics import Press
from tests.common import load_device_config

LAYOUT = parse_layout(load_device_config("reference_3.1.9-V2")["info"])  # buttons 3-8; 3 and 4 page
LIGHT = Condition("on", "light.kitchen")
TEMPLATE = Condition("template", template="{{ true }}")


def _settings(*indicators: Indicator) -> DeviceSettings:
    default = default_settings()
    return DeviceSettings(general=default.general, home=HomeSettings(indicators=indicators))


def _actions(*indicators: Indicator) -> dict:
    return feature_actions(_settings(*indicators), LAYOUT)


def test_toggle_defaults_to_the_condition_entity() -> None:
    assert _actions(Indicator(5, LIGHT, action=PressAction("toggle"))) == {
        "5-1": CallService("homeassistant", "toggle", "light.kitchen")
    }


def test_toggle_can_name_another_entity() -> None:
    action = PressAction("toggle", "switch.fan")
    assert _actions(Indicator(5, TEMPLATE, action=action)) == {
        "5-1": CallService("homeassistant", "toggle", "switch.fan")
    }


@pytest.mark.parametrize("entity", ["script.goodnight", "scene.movie"])
def test_run_turns_on_a_script_or_scene(entity) -> None:
    domain = entity.split(".")[0]
    assert _actions(Indicator(6, LIGHT, action=PressAction("run", entity))) == {
        "6-1": CallService(domain, "turn_on", entity)
    }


def test_jump_sets_the_page() -> None:
    assert _actions(Indicator(5, LIGHT, action=PressAction("page", page=1))) == {"5-1": SetPage(1)}


def test_no_action_or_nothing_to_toggle_does_nothing() -> None:
    assert _actions(Indicator(5, LIGHT), Indicator(6, TEMPLATE, action=PressAction("toggle"))) == {}


@pytest.mark.parametrize("button", [1, 3])
def test_missing_and_navigation_buttons_get_no_action(button) -> None:
    assert _actions(Indicator(button, LIGHT, action=PressAction("toggle"))) == {}


def _press(button: str, **kw) -> PressInput:
    settings = _settings(Indicator(5, LIGHT, action=PressAction("toggle")))
    return PressInput(
        button=button,
        event=kw.pop("event", Press.CLICK),
        page=1,
        nav=nav_buttons(LAYOUT),
        order=(1,),
        actions=feature_actions(settings, LAYOUT),
        **kw,
    )


def test_a_click_runs_the_action() -> None:
    assert route(_press("5-1")) == [CallService("homeassistant", "toggle", "light.kitchen")]


@pytest.mark.parametrize("event", [Press.RELEASE, Press.SHORT, Press.LONG])
def test_only_a_click_runs_the_action(event) -> None:
    assert route(_press("5-1", event=event)) == []


def test_wake_and_acknowledge_come_before_the_action() -> None:
    assert route(_press("5-1", screen_off=True)) == [Wake()]
    assert route(_press("5-1", pending_ack="co2")) == [Acknowledge("co2")]


def test_other_buttons_have_no_action() -> None:
    assert route(_press("6-1")) == []


def test_a_jump_to_a_missing_page_is_a_problem() -> None:
    settings = _settings(Indicator(5, LIGHT, action=PressAction("page", page=2)))
    assert validate(settings, LAYOUT) == [Problem("indicator_page_missing", "home/indicator/5")]


def test_a_toggle_without_an_entity_is_a_problem() -> None:
    settings = _settings(Indicator(5, TEMPLATE, action=PressAction("toggle")))
    assert validate(settings, LAYOUT) == [Problem("indicator_toggle_entity_missing", "home/indicator/5")]


@pytest.mark.parametrize(
    "action",
    [
        PressAction(),
        PressAction("toggle"),
        PressAction("toggle", "fan.x"),
        PressAction("run", "scene.a"),
        PressAction("page", page=1),
    ],
)
def test_actions_round_trip_through_dict(action) -> None:
    settings = _settings(Indicator(5, LIGHT, action=action))
    assert DeviceSettings.from_dict(settings.to_dict()) == settings


@pytest.mark.parametrize(
    "action",
    [
        {"kind": "blink"},
        {"kind": "run", "entity": "light.kitchen"},
        {"kind": "run"},
        {"kind": "toggle", "entity": 5},
        {"kind": "toggle", "entity": "switch.a, switch.b"},
        {"kind": "run", "entity": "script"},
        {"kind": "run", "entity": "script.a,script.b"},
        {"kind": "run", "entity": "Script.Goodnight"},
        {"kind": "page"},
        {"kind": "page", "page": 0},
        {"kind": "page", "page": "2"},
        "toggle",
    ],
)
def test_malformed_actions_are_refused(action) -> None:
    data = _settings(Indicator(5, LIGHT)).to_dict()
    data["home"]["indicators"][0]["action"] = action
    with pytest.raises(SettingsError):
        DeviceSettings.from_dict(data)


def test_older_indicators_have_no_action() -> None:
    data = _settings(Indicator(5, LIGHT)).to_dict()
    del data["home"]["indicators"][0]["action"]
    assert DeviceSettings.from_dict(data).home.indicators[0].action == PressAction()


def test_action_only_button_has_no_status_led_and_runs_action() -> None:
    btn = Indicator(5, None, off_color=0x202020, label="Night", action=PressAction("run", "script.goodnight"))
    settings = _settings(btn)
    assert DeviceSettings.from_dict(settings.to_dict()) == settings
    assert validate(settings, LAYOUT) == []
    assert led_layers([btn], Inputs()) == []
    assert feature_actions(settings, LAYOUT) == {"5-1": CallService("script", "turn_on", "script.goodnight")}
    compiled = {b["buttonid"]: b for b in buttons(settings, LAYOUT)}
    assert "5-1" in compiled
    assert compiled["5-1"]["label"] == "Night"


def test_action_only_toggle_requires_explicit_entity() -> None:
    missing = _settings(Indicator(5, None, action=PressAction("toggle")))
    assert validate(missing, LAYOUT) == [Problem("indicator_toggle_entity_missing", "home/indicator/5")]
    assert feature_actions(missing, LAYOUT) == {}

    explicit = _settings(
        Indicator(5, None, label_entity="sensor.temp", action=PressAction("toggle", "light.kitchen"))
    )
    assert validate(explicit, LAYOUT) == []
    assert feature_actions(explicit, LAYOUT) == {
        "5-1": CallService("homeassistant", "toggle", "light.kitchen")
    }
    assert "sensor.temp" in requirements(explicit).entities
