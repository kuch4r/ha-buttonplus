"""Notification rules: triggers, highest priority wins, auto-clear, the LEDs they light."""

from datetime import UTC, datetime

import pytest

from custom_components.buttonplus.core.compiler import Problem, buttons, requirements, validate
from custom_components.buttonplus.core.inputs import EntityState, Inputs, Notification
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.notifications import active_rule, is_active
from custom_components.buttonplus.core.render import render
from custom_components.buttonplus.core.settings import (
    Condition,
    DeviceSettings,
    General,
    HomeSettings,
    Indicator,
    NotificationRule,
    SettingsError,
    default_settings,
)
from custom_components.buttonplus.core.topics import Topics
from tests.common import load_device_config

LAYOUT = parse_layout(load_device_config("reference_3.1.9-V2")["info"])  # buttons 3-8; 3 and 4 page
TOPICS = Topics("btn_kitchen")
NOW = datetime(2026, 12, 12, 7, 5, tzinfo=UTC)
CO2 = Condition("above", "sensor.co2", value=1000)
DOOR = Condition("on", "binary_sensor.door")


def _rule(rule_id: str, trigger: Condition, **kw) -> NotificationRule:
    return NotificationRule(rule_id, trigger, **kw)


def _settings(*rules: NotificationRule, indicators: tuple[Indicator, ...] = ()) -> DeviceSettings:
    return DeviceSettings(general=General(notifications=rules), home=HomeSettings(indicators=indicators))


def _inputs(co2: float = 600, door: str = "off", **extra) -> Inputs:
    states = {"sensor.co2": EntityState(str(co2), {}), "binary_sensor.door": EntityState(door, {})}
    return Inputs(states=states | extra.pop("states", {}), **extra)


def _leds(settings: DeviceSettings, inputs: Inputs) -> dict[str, str]:
    desired = render(settings, LAYOUT, TOPICS, NOW, inputs).desired
    return {topic: value for topic, value in desired.items() if "/rgb/set" in topic}


def _led(button: str, side: str = "wall") -> str:
    return TOPICS.led_rgb_set(button, side)


@pytest.mark.parametrize(
    ("trigger", "inputs", "active"),
    [
        (CO2, _inputs(co2=1200), True),
        (CO2, _inputs(co2=900), False),
        (Condition("update"), _inputs(states={"update.fw": EntityState("on", {})}), True),
        (Condition("update"), _inputs(states={"update.fw": EntityState("off", {})}), False),
        (Condition("notification"), _inputs(notifications={"n": Notification("n", None, "Hi")}), True),
        (Condition("notification"), _inputs(), False),
        (Condition("template", template="{{ 1 }}"), _inputs(templates={"{{ 1 }}": "True"}), True),
    ],
)
def test_triggers(trigger, inputs, active) -> None:
    assert is_active(_rule("r", trigger), inputs) is active


def test_the_first_active_rule_wins() -> None:
    co2, door = _rule("co2", CO2), _rule("door", DOOR)
    assert active_rule((co2, door), _inputs(co2=1200, door="on")) == co2
    assert active_rule((co2, door), _inputs(door="on")) == door
    assert active_rule((co2, door), _inputs()) is None


def test_an_active_rule_lights_every_wall_led_on_every_page() -> None:
    leds = _leds(_settings(_rule("co2", CO2, color=0xFF0000)), _inputs(co2=1200))
    walls = {_led(b) for b in ("3-0", "4-0", "5-1", "6-1", "7-1", "8-1")}
    assert {t for t, v in leds.items() if v == "#FF0000"} == walls
    assert {v for t, v in leds.items() if t not in walls} == {"#000000"}


def test_a_cleared_rule_turns_its_leds_off() -> None:
    leds = _leds(_settings(_rule("co2", CO2)), _inputs())
    assert len(leds) == 12
    assert set(leds.values()) == {"#000000"}


def test_a_rule_lights_only_its_buttons_and_sides() -> None:
    rule = _rule("door", DOOR, color=0x0000FF, sides=("front",), buttons=(5, 3))
    leds = _leds(_settings(rule), _inputs(door="on"))
    assert {t for t, v in leds.items() if v != "#000000"} == {_led("5-1", "front"), _led("3-0", "front")}


def test_only_the_winner_is_shown() -> None:
    rules = (_rule("co2", CO2, color=0xFF0000, buttons=(5,)), _rule("door", DOOR, color=0x0000FF))
    leds = _leds(_settings(*rules), _inputs(co2=1200, door="on"))
    assert {t: v for t, v in leds.items() if v != "#000000"} == {_led("5-1"): "#FF0000"}


def test_a_notification_outranks_an_indicator_and_the_indicator_returns() -> None:
    indicator = Indicator(5, DOOR, color=0x00FF00)
    settings = _settings(_rule("co2", CO2, color=0xFF0000), indicators=(indicator,))
    assert _leds(settings, _inputs(co2=1200, door="on"))[_led("5-1")] == "#FF0000"
    assert _leds(settings, _inputs(door="on"))[_led("5-1")] == "#00FF00"


def test_without_rules_no_blank_buttons_are_compiled() -> None:
    assert [b["buttonid"] for b in buttons(default_settings(), LAYOUT)] == ["3-0", "4-0"]


def test_with_rules_every_other_button_is_compiled_blank_on_home() -> None:
    settings = _settings(_rule("co2", CO2), indicators=(Indicator(6, DOOR, label="Door"),))
    compiled = buttons(settings, LAYOUT)
    assert [b["buttonid"] for b in compiled] == ["3-0", "4-0", "6-1", "5-1", "7-1", "8-1"]
    assert {b["label"] for b in compiled if b["buttonid"] in ("5-1", "7-1", "8-1")} == {""}


def test_rules_require_their_inputs() -> None:
    rules = (
        _rule("co2", CO2),
        _rule("fw", Condition("update")),
        _rule("ha", Condition("notification")),
        _rule("t", Condition("template", template=" {{ x }} ")),
    )
    needed = requirements(_settings(*rules))
    assert needed.entities == {"sensor.co2"}
    assert needed.domains == {"update"}
    assert needed.notifications is True
    assert needed.templates == {"{{ x }}"}


def test_a_rule_on_a_missing_button_is_a_problem() -> None:
    settings = _settings(_rule("co2", CO2, buttons=(1, 5)))
    assert validate(settings, LAYOUT) == [Problem("notification_button_missing", "general/notification/co2")]


def test_rules_round_trip_through_dict() -> None:
    rules = (
        _rule("co2", CO2, color=0x123456, sides=("front", "wall"), buttons=(5,), clear="press", text="CO2!"),
        _rule("fw", Condition("update")),
        _rule("ha", Condition("notification")),
    )
    settings = _settings(*rules)
    assert DeviceSettings.from_dict(settings.to_dict()) == settings


def test_older_settings_have_no_rules() -> None:
    data = default_settings().to_dict()
    del data["general"]["notifications"]
    assert DeviceSettings.from_dict(data).general.notifications == ()


def test_rule_only_triggers_are_not_indicator_conditions() -> None:
    data = default_settings().to_dict()
    data["home"]["indicators"] = [{"button": 5, "condition": {"kind": "update"}}]
    with pytest.raises(SettingsError):
        DeviceSettings.from_dict(data)


@pytest.mark.parametrize(
    "change",
    [
        {"id": ""},
        {"trigger": {"kind": "blink"}},
        {"color": "red"},
        {"sides": []},
        {"buttons": [5, 5]},
        {"buttons": [0]},
        {"clear": "never"},
        {"text": 3},
    ],
)
def test_malformed_rules_are_refused(change) -> None:
    data = _settings(_rule("co2", CO2)).to_dict()
    data["general"]["notifications"][0] |= change
    with pytest.raises(SettingsError):
        DeviceSettings.from_dict(data)


def test_rule_ids_are_unique() -> None:
    data = _settings(_rule("co2", CO2), _rule("co2", DOOR)).to_dict()
    with pytest.raises(SettingsError):
        DeviceSettings.from_dict(data)
