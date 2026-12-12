"""The notification line: a Home widget showing the shown rule's text."""

from datetime import UTC, datetime

from custom_components.buttonplus.core.compiler import slot_map, validate
from custom_components.buttonplus.core.inputs import EntityState, Inputs
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.notifications import Notice
from custom_components.buttonplus.core.plan import Problem
from custom_components.buttonplus.core.preview import page_model
from custom_components.buttonplus.core.render import render
from custom_components.buttonplus.core.settings import (
    Condition,
    DeviceSettings,
    General,
    HomeSettings,
    NotificationRule,
    Widget,
)
from custom_components.buttonplus.core.topics import Topics
from tests.common import load_device_config

LAYOUT = parse_layout(load_device_config("reference_3.1.9-V2")["info"])
TOPICS = Topics("btn_kitchen")
NOW = datetime(2026, 12, 12, 7, 5, tzinfo=UTC)
CO2 = NotificationRule("co2", Condition("above", "sensor.co2", value=1000), text="Open a window")
DOOR = NotificationRule("door", Condition("on", "binary_sensor.door"), text="Łazienka door")
LATCHED = NotificationRule("bell", Condition("on", "binary_sensor.bell"), clear="press", text="Doorbell")


def _settings(*rules: NotificationRule, fontsize: int = 2) -> DeviceSettings:
    line = Widget(id="line", source="notification", x=0, y=60, width=100, fontsize=fontsize, align="center")
    return DeviceSettings(general=General(notifications=rules), home=HomeSettings(widgets=(line,)))


def _inputs(co2: str = "400", door: str = "off") -> Inputs:
    return Inputs(states={"sensor.co2": EntityState(co2, {}), "binary_sensor.door": EntityState(door, {})})


def _line(settings: DeviceSettings, inputs: Inputs, notices: dict | None = None) -> str:
    topic = TOPICS.item_value_set(slot_map(settings, LAYOUT)["home/line"])
    return render(settings, LAYOUT, TOPICS, NOW, inputs, notices).desired[topic]


def test_the_active_rule_text_appears() -> None:
    assert _line(_settings(CO2, DOOR), _inputs(co2="1200")) == "Open a window"


def test_the_highest_priority_rule_text_wins() -> None:
    assert _line(_settings(CO2, DOOR), _inputs(co2="1200", door="on")) == "Open a window"
    assert _line(_settings(DOOR, CO2), _inputs(co2="1200", door="on")) == "Lazienka door"  # transliterated


def test_the_line_is_empty_when_no_rule_is_shown() -> None:
    assert _line(_settings(CO2, DOOR), _inputs()) == ""


def test_a_pending_press_rule_shows_its_text_until_acknowledged() -> None:
    settings = _settings(LATCHED)
    assert _line(settings, _inputs(), {"bell": Notice(True)}) == "Doorbell"
    assert _line(settings, _inputs(), {"bell": Notice(False)}) == ""


def test_the_preview_shows_the_line() -> None:
    model, _ = page_model(_settings(LATCHED), LAYOUT, NOW, _inputs(), {"bell": Notice(True)})
    assert "Doorbell" in [item["value"] for item in model["items"]]


def test_text_the_line_font_cannot_draw_blocks_apply() -> None:
    """Large fonts have no letters."""
    assert Problem("notification_text_undrawable", "general/notification/co2") in validate(
        _settings(CO2, fontsize=5), LAYOUT
    )
    assert not [p for p in validate(_settings(CO2, fontsize=2), LAYOUT) if p.code.startswith("notification")]


def test_without_a_line_rule_text_is_not_checked() -> None:
    settings = DeviceSettings(general=General(notifications=(CO2,)), home=HomeSettings(widgets=()))
    assert not [p for p in validate(settings, LAYOUT) if p.code == "notification_text_undrawable"]


def test_a_notification_widget_round_trips() -> None:
    settings = _settings(CO2)
    assert DeviceSettings.from_dict(settings.to_dict()) == settings
