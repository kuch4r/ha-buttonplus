"""Tests for Step 4.2: Lights toggle buttons and state-driven LEDs."""

from __future__ import annotations

from datetime import UTC, datetime

from custom_components.buttonplus.core.actions import CallService, SetLocal
from custom_components.buttonplus.core.compiler import requirements, validate
from custom_components.buttonplus.core.features.lights import LIGHTS
from custom_components.buttonplus.core.inputs import EntityState, Inputs
from custom_components.buttonplus.core.layout import Layout, Module, ModuleType
from custom_components.buttonplus.core.presses import page_actions
from custom_components.buttonplus.core.render import render
from custom_components.buttonplus.core.settings import (
    DeviceSettings,
    FeaturePage,
    General,
    HomeSettings,
    LightButton,
    LightsSettings,
)
from custom_components.buttonplus.core.topics import Topics, button_id, color_payload

NOW = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)
TOPICS = Topics("btn_kitchen")
LAYOUT = Layout(
    (
        Module(1, ModuleType.BAR),
        Module(2, ModuleType.BAR),
        Module(3, ModuleType.DISPLAY),
    )
)


def _settings(*light_buttons: LightButton) -> DeviceSettings:
    return DeviceSettings(
        general=General(),
        home=HomeSettings(),
        pages=(
            FeaturePage(
                id="lights",
                type="lights",
                config=LightsSettings(buttons=light_buttons),
            ),
        ),
    )


def test_light_button_press_toggles_entity_and_records_last_entity() -> None:
    cfg = LightsSettings(buttons=(LightButton(button=1, kind="light", entity="light.island"),))
    actions = LIGHTS.on_press(cfg, "lights", 1, Inputs(), None)
    assert actions == [
        SetLocal("lights", {"last_entity": "light.island", "last_light": "light.island"}),
        CallService("light", "toggle", "light.island"),
    ]


def test_toggling_scene_light_immediately_clears_active_scene_during_settle_window() -> None:
    cfg = LightsSettings(
        buttons=(
            LightButton(button=1, kind="scenes", scenes=("scene.dinner", "scene.bright")),
            LightButton(button=2, kind="light", entity="light.island"),
        )
    )
    inp = Inputs(
        states={
            "scene.dinner": EntityState("ok", {"entity_id": ["light.island"]}),
            "light.island": EntityState("on", {"brightness": 180}),
        }
    )
    local_after_scene = LIGHTS.on_press(cfg, "lights", 1, inp, None, now=NOW)[0].value  # type: ignore[union-attr]
    assert local_after_scene["active_scene"] == "scene.dinner"

    # Toggle light.island immediately (still within settle window) -> active scene cleared
    local_after_toggle = LIGHTS.on_press(cfg, "lights", 2, inp, local_after_scene, now=NOW)[0].value  # type: ignore[union-attr]
    assert "active_scene" not in local_after_toggle
    assert "active_scene_button" not in local_after_toggle
    assert local_after_toggle["last_entity"] == "light.island"


def test_light_button_led_tracks_light_state() -> None:
    s = _settings(
        LightButton(button=1, kind="light", entity="light.island", label="Island", color=0xFFAA00),
        LightButton(button=2, kind="light", entity="light.sink", color=0x00CCFF),
    )
    inp_on = Inputs(
        states={
            "light.island": EntityState("on", {"brightness": 200, "friendly_name": "Kitchen Island"}),
            "light.sink": EntityState("off", {"friendly_name": "Sink"}),
        }
    )
    r = render(s, LAYOUT, TOPICS, NOW, inp_on)
    assert r.desired[TOPICS.led_on_set(button_id(1, 2), "front")] == "1"
    assert r.desired[TOPICS.led_rgb_set(button_id(1, 2), "front")] == color_payload(0xFFAA00)
    assert r.desired[TOPICS.led_on_set(button_id(2, 2), "front")] == "0"
    assert r.desired[TOPICS.button_label_set(button_id(1, 2))] == "Island"
    assert r.desired[TOPICS.button_label_set(button_id(2, 2))] == "Sink"

    # Unavailable light -> LED off
    inp_unavail = Inputs(states={"light.island": EntityState("unavailable", {})})
    r2 = render(s, LAYOUT, TOPICS, NOW, inp_unavail)
    assert r2.desired[TOPICS.led_on_set(button_id(1, 2), "front")] == "0"


def test_light_button_validation_requirements_and_page_actions() -> None:
    s = _settings(
        LightButton(button=1, kind="light", entity="light.island"),
        LightButton(button=2, kind="light", entity=""),
    )
    reqs = requirements(s)
    assert "light.island" in reqs.entities
    assert "light" not in reqs.domains

    problems = validate(s, LAYOUT)
    assert any(p.code == "lights_entity_missing" for p in problems)

    acts = page_actions(s, LAYOUT, Inputs())
    assert button_id(1, 2) in acts
    assert button_id(2, 2) not in acts
