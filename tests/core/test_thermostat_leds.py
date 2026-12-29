"""Step 3.4: Thermostat LEDs (heating, off, window open, notification priority, page isolation)."""

from __future__ import annotations

from datetime import UTC, datetime

from custom_components.buttonplus.core.compositor import LedLayer, Priority
from custom_components.buttonplus.core.features.thermostat import (
    COLOR_HEATING,
    COLOR_OFF,
    COLOR_WINDOW_OPEN,
    THERMOSTAT,
)
from custom_components.buttonplus.core.inputs import EntityState, Inputs
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.render import render
from custom_components.buttonplus.core.settings import (
    Condition,
    DeviceSettings,
    FeaturePage,
    NotificationRule,
    ThermostatButtons,
    ThermostatSettings,
    default_settings,
)
from custom_components.buttonplus.core.topics import Topics, button_id, color_payload
from tests.common import load_device_config

LAYOUT = parse_layout(load_device_config("reference_3.1.9-V2")["info"])
TOPICS = Topics("kitchen")
NOW = datetime(2026, 4, 21, 12, 0, tzinfo=UTC)


def _settings(*pages: FeaturePage, notifications: tuple[NotificationRule, ...] = ()) -> DeviceSettings:
    base = default_settings()
    return DeviceSettings(
        general=base.general.__class__(
            brightness=base.general.brightness,
            navigation=base.general.navigation,
            notifications=notifications,
        ),
        home=base.home,
        pages=pages,
    )


def _thermostat_page(page_id: str = "t1", **kwargs) -> FeaturePage:
    defaults = {
        "entity": "climate.kitchen",
        "buttons": ThermostatButtons(up=5, down=6, power=7, mode=8),
    }
    defaults.update(kwargs)
    return FeaturePage(id=page_id, type="thermostat", config=ThermostatSettings(**defaults))


def test_heating_lights_up_and_down_orange() -> None:
    page = _thermostat_page()
    inputs = Inputs(states={"climate.kitchen": EntityState("heat", {"hvac_action": "heating"})})
    layers = THERMOSTAT.led_layers(page.config, 2, inputs, LAYOUT)
    assert layers == [
        LedLayer(5, "front", COLOR_HEATING, Priority.FEATURE, 2),
        LedLayer(6, "front", COLOR_HEATING, Priority.FEATURE, 2),
    ]

    desired = render(_settings(page), LAYOUT, TOPICS, NOW, inputs).desired
    for pos in (5, 6):
        btn = button_id(pos, 2)
        assert desired[TOPICS.led_rgb_set(btn, "front")] == color_payload(COLOR_HEATING)
        assert desired[TOPICS.led_on_set(btn, "front")] == "1"
    power_btn = button_id(7, 2)
    assert desired[TOPICS.led_on_set(power_btn, "front")] == "0"


def test_off_lights_power_button_red() -> None:
    page = _thermostat_page()
    inputs = Inputs(states={"climate.kitchen": EntityState("off", {})})
    layers = THERMOSTAT.led_layers(page.config, 2, inputs, LAYOUT)
    assert layers == [LedLayer(7, "front", COLOR_OFF, Priority.FEATURE, 2)]

    desired = render(_settings(page), LAYOUT, TOPICS, NOW, inputs).desired
    power_btn = button_id(7, 2)
    assert desired[TOPICS.led_rgb_set(power_btn, "front")] == color_payload(COLOR_OFF)
    assert desired[TOPICS.led_on_set(power_btn, "front")] == "1"
    assert desired[TOPICS.led_on_set(button_id(5, 2), "front")] == "0"


def test_window_open_lights_wall_leds_blue() -> None:
    page = _thermostat_page(
        window_sensors=("binary_sensor.window",),
        buttons=ThermostatButtons(up=5, down=6),
    )
    inputs = Inputs(
        states={
            "climate.kitchen": EntityState("heat", {"hvac_action": "heating"}),
            "binary_sensor.window": EntityState("on", {}),
        }
    )
    desired = render(_settings(page), LAYOUT, TOPICS, NOW, inputs).desired
    # Both assigned (5, 6) and unassigned (7, 8) non-nav buttons get the blue wall light.
    for pos in (5, 6, 7, 8):
        btn = button_id(pos, 2)
        assert desired[TOPICS.led_rgb_set(btn, "wall")] == color_payload(COLOR_WINDOW_OPEN)
        assert desired[TOPICS.led_on_set(btn, "wall")] == "1"
        assert desired[TOPICS.led_on_set(btn, "front")] == "0"


def test_auto_vacation_and_unavailable_leave_leds_off() -> None:
    page = _thermostat_page()
    for states in (
        {"climate.kitchen": EntityState("heat", {"hvac_action": "idle"})},
        {"climate.kitchen": EntityState("heat", {"preset_mode": "away"})},
        {"climate.kitchen": EntityState("unavailable", {})},
        {},
    ):
        assert THERMOSTAT.led_layers(page.config, 2, Inputs(states=states), LAYOUT) == []


def test_notification_overrides_thermostat_leds() -> None:
    rule = NotificationRule(
        id="alert",
        trigger=Condition(kind="equals", entity="binary_sensor.alarm", value="on"),
        color=0x00FF00,
        sides=("front", "wall"),
    )
    page = _thermostat_page()
    inputs = Inputs(
        states={
            "climate.kitchen": EntityState("heat", {"hvac_action": "heating"}),
            "binary_sensor.alarm": EntityState("on", {}),
        }
    )
    desired = render(_settings(page, notifications=(rule,)), LAYOUT, TOPICS, NOW, inputs).desired
    up_btn = button_id(5, 2)
    assert desired[TOPICS.led_rgb_set(up_btn, "front")] == color_payload(0x00FF00)
    assert desired[TOPICS.led_on_set(up_btn, "front")] == "1"


def test_two_thermostat_pages_keep_leds_isolated() -> None:
    p1 = _thermostat_page("t1", entity="climate.kitchen")
    p2 = _thermostat_page("t2", entity="climate.bedroom")
    inputs = Inputs(
        states={
            "climate.kitchen": EntityState("heat", {"hvac_action": "heating"}),
            "climate.bedroom": EntityState("off", {}),
        }
    )
    desired = render(_settings(p1, p2), LAYOUT, TOPICS, NOW, inputs).desired
    assert desired[TOPICS.led_rgb_set(button_id(5, 2), "front")] == color_payload(COLOR_HEATING)
    assert desired[TOPICS.led_on_set(button_id(7, 2), "front")] == "0"
    assert desired[TOPICS.led_rgb_set(button_id(7, 3), "front")] == color_payload(COLOR_OFF)
    assert desired[TOPICS.led_on_set(button_id(5, 3), "front")] == "0"
