"""Tests for Step 4.1: Lights scene buttons (single and cycle, active-scene label and LED)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.buttonplus.core.actions import CallService, SetLocal
from custom_components.buttonplus.core.compiler import buttons, requirements, validate
from custom_components.buttonplus.core.features.lights import LIGHTS, reconcile_local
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
    SettingsError,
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


def _settings(*light_buttons: LightButton, dim_entity: str = "") -> DeviceSettings:
    return DeviceSettings(
        general=General(),
        home=HomeSettings(),
        pages=(
            FeaturePage(
                id="lights",
                type="lights",
                config=LightsSettings(dim_entity=dim_entity, buttons=light_buttons),
            ),
        ),
    )


def _inputs(states: dict[str, EntityState]) -> Inputs:
    return Inputs(states=states)


def test_lights_settings_round_trip() -> None:
    s = _settings(
        LightButton(
            button=1,
            kind="scenes",
            scenes=("scene.relax", "scene.bright"),
            label="Mood",
            color=0x00FF00,
        ),
        LightButton(button=2, kind="scenes", scenes=("scene.night",)),
        dim_entity="light.kitchen",
    )
    loaded = DeviceSettings.from_dict(s.to_dict())
    assert loaded == s
    assert isinstance(loaded.pages[0].config, LightsSettings)


def test_lights_settings_rejects_duplicate_buttons() -> None:
    with pytest.raises(SettingsError):
        LightsSettings.from_dict(
            {
                "buttons": [
                    {"button": 1, "kind": "scenes", "scenes": ["scene.a"]},
                    {"button": 1, "kind": "scenes", "scenes": ["scene.b"]},
                ]
            }
        )


def test_lights_settings_rejects_duplicate_scenes_on_button() -> None:
    with pytest.raises(SettingsError):
        LightButton.from_dict({"button": 1, "kind": "scenes", "scenes": ["scene.a", "scene.a"]})


def test_single_scene_press_activates_scene_and_sets_local_state() -> None:
    cfg = LightsSettings(buttons=(LightButton(button=1, kind="scenes", scenes=("scene.dinner",)),))
    inp = _inputs(
        {
            "scene.dinner": EntityState(
                "2026-06-15", {"friendly_name": "Dinner", "entity_id": ["light.table"]}
            ),
            "light.table": EntityState("on", {"brightness": 180}),
        }
    )
    actions = LIGHTS.on_press(cfg, "lights", 1, inp, None)
    assert len(actions) == 2
    assert isinstance(actions[0], SetLocal)
    assert actions[0].page == "lights"
    assert actions[0].value["active_scene"] == "scene.dinner"
    assert actions[0].value["active_scene_button"] == 1
    assert actions[0].value["scene_snapshot"]["light.table"][:2] == ["on", 180]
    assert actions[1] == CallService("scene", "turn_on", "scene.dinner")


def test_cycle_scene_button_advances_and_wraps() -> None:
    cfg = LightsSettings(
        buttons=(
            LightButton(button=1, kind="scenes", scenes=("scene.relax", "scene.bright", "scene.night")),
        )
    )
    inp = _inputs({})

    # Press 1 -> scene.relax
    a1 = LIGHTS.on_press(cfg, "lights", 1, inp, None)
    assert a1[1] == CallService("scene", "turn_on", "scene.relax")
    local = a1[0].value  # type: ignore[union-attr]

    # Press 2 -> scene.bright
    a2 = LIGHTS.on_press(cfg, "lights", 1, inp, local)
    assert a2[1] == CallService("scene", "turn_on", "scene.bright")
    local = a2[0].value  # type: ignore[union-attr]

    # Press 3 -> scene.night
    a3 = LIGHTS.on_press(cfg, "lights", 1, inp, local)
    assert a3[1] == CallService("scene", "turn_on", "scene.night")
    local = a3[0].value  # type: ignore[union-attr]

    # Press 4 -> wraps to scene.relax
    a4 = LIGHTS.on_press(cfg, "lights", 1, inp, local)
    assert a4[1] == CallService("scene", "turn_on", "scene.relax")


def test_pressing_another_scene_button_switches_active_button() -> None:
    cfg = LightsSettings(
        buttons=(
            LightButton(button=1, kind="scenes", scenes=("scene.a", "scene.b")),
            LightButton(button=2, kind="scenes", scenes=("scene.c",)),
        )
    )
    inp = _inputs({})
    local = LIGHTS.on_press(cfg, "lights", 1, inp, None)[0].value  # type: ignore[union-attr]
    assert local["active_scene_button"] == 1

    local2 = LIGHTS.on_press(cfg, "lights", 2, inp, local)[0].value  # type: ignore[union-attr]
    assert local2["active_scene_button"] == 2
    assert local2["active_scene"] == "scene.c"

    # Returning to button 1 starts from its first scene again
    a3 = LIGHTS.on_press(cfg, "lights", 1, inp, local2)
    assert a3[1] == CallService("scene", "turn_on", "scene.a")


def test_reconcile_local_clears_active_scene_when_scene_light_changes() -> None:
    cfg = LightsSettings(buttons=(LightButton(button=1, kind="scenes", scenes=("scene.dinner",)),))
    inp_before = _inputs(
        {
            "scene.dinner": EntityState("2026-06-15", {"entity_id": ["light.table", "light.wall"]}),
            "light.table": EntityState("on", {"brightness": 180}),
            "light.wall": EntityState("on", {"brightness": 90}),
        }
    )
    local = LIGHTS.on_press(cfg, "lights", 1, inp_before, None)[0].value  # type: ignore[union-attr]

    # Same light states -> stays active
    assert reconcile_local(cfg, inp_before, local)["active_scene"] == "scene.dinner"

    # Brightness of one light changes -> active scene cleared
    inp_after = _inputs(
        {
            "scene.dinner": EntityState("2026-06-15", {"entity_id": ["light.table", "light.wall"]}),
            "light.table": EntityState("on", {"brightness": 255}),
            "light.wall": EntityState("on", {"brightness": 90}),
        }
    )
    cleared = reconcile_local(cfg, inp_after, local)
    assert "active_scene" not in cleared
    assert "active_scene_button" not in cleared
    assert "scene_snapshot" not in cleared

    # Color / color-temp change at same brightness -> also clears active scene
    inp_color_before = _inputs(
        {
            "scene.dinner": EntityState("2026-06-15", {"entity_id": ["light.table"]}),
            "light.table": EntityState("on", {"brightness": 180, "color_temp_kelvin": 2700}),
        }
    )
    local_color = LIGHTS.on_press(cfg, "lights", 1, inp_color_before, None)[0].value  # type: ignore[union-attr]
    inp_color_after = _inputs(
        {
            "scene.dinner": EntityState("2026-06-15", {"entity_id": ["light.table"]}),
            "light.table": EntityState("on", {"brightness": 180, "color_temp_kelvin": 4000}),
        }
    )
    assert "active_scene" not in reconcile_local(cfg, inp_color_after, local_color)


def test_reconcile_local_absorbs_scene_transitions_during_settle_window() -> None:
    cfg = LightsSettings(buttons=(LightButton(button=1, kind="scenes", scenes=("scene.dinner",)),))
    inp_before = _inputs(
        {
            "scene.dinner": EntityState("2026-06-15", {"entity_id": ["light.table"]}),
            "light.table": EntityState("off", {"brightness": None}),
        }
    )
    local = LIGHTS.on_press(cfg, "lights", 1, inp_before, None, now=NOW)[0].value  # type: ignore[union-attr]

    # 1s later: scene turns light.table on -> absorbed into snapshot, stays active
    inp_settled = _inputs(
        {
            "scene.dinner": EntityState("2026-06-15", {"entity_id": ["light.table"]}),
            "light.table": EntityState("on", {"brightness": 180}),
        }
    )
    during = reconcile_local(cfg, inp_settled, local, now=NOW + timedelta(seconds=1))
    assert during["active_scene"] == "scene.dinner"
    assert during["scene_snapshot"]["light.table"][:2] == ["on", 180]

    # 10s later: same state -> still active
    after_same = reconcile_local(cfg, inp_settled, during, now=NOW + timedelta(seconds=10))
    assert after_same["active_scene"] == "scene.dinner"

    # 11s later: user dims light.table -> active scene cleared
    inp_changed = _inputs(
        {
            "scene.dinner": EntityState("2026-06-15", {"entity_id": ["light.table"]}),
            "light.table": EntityState("on", {"brightness": 120}),
        }
    )
    after_change = reconcile_local(cfg, inp_changed, after_same, now=NOW + timedelta(seconds=11))
    assert "active_scene" not in after_change


def test_render_publishes_active_scene_label_and_led() -> None:
    s = _settings(
        LightButton(
            button=1,
            kind="scenes",
            scenes=("scene.relax", "scene.bright"),
            label="Scenes",
            color=0x00FF88,
        ),
        LightButton(button=2, kind="scenes", scenes=("scene.night",), label="Night", color=0x3366FF),
    )
    layout = LAYOUT
    inp = _inputs(
        {
            "scene.relax": EntityState("ok", {"friendly_name": "Relax"}),
            "scene.bright": EntityState("ok", {"friendly_name": "Bright"}),
            "scene.night": EntityState("ok", {"friendly_name": "Night"}),
        }
    )

    # Before any press: button 1 shows its configured label, LED is off
    r0 = render(s, layout, TOPICS, NOW, inp)
    assert r0.desired[TOPICS.button_label_set(button_id(1, 2))] == "Scenes"
    assert r0.desired[TOPICS.led_on_set(button_id(1, 2), "front")] == "0"

    # After activating scene.bright on button 1: label shows "Bright" and LED is lit
    local = {"lights": {"active_scene": "scene.bright", "active_scene_button": 1}}
    r1 = render(s, layout, TOPICS, NOW, inp, local=local)
    assert r1.desired[TOPICS.button_label_set(button_id(1, 2))] == "Bright"
    assert r1.desired[TOPICS.led_on_set(button_id(1, 2), "front")] == "1"
    assert r1.desired[TOPICS.led_rgb_set(button_id(1, 2), "front")] == color_payload(0x00FF88)
    assert r1.desired[TOPICS.led_on_set(button_id(2, 2), "front")] == "0"

    # Reassigning button 1 to a different scene does not falsely light the LED
    s_reassigned = _settings(
        LightButton(button=1, kind="scenes", scenes=("scene.other",), label="Other", color=0x00FF88)
    )
    r2 = render(s_reassigned, layout, TOPICS, NOW, inp, local=local)
    assert r2.desired[TOPICS.led_on_set(button_id(1, 2), "front")] == "0"


def test_page_actions_requirements_validation_and_compiled_buttons() -> None:
    s = _settings(
        LightButton(button=1, kind="scenes", scenes=("scene.relax",)),
        LightButton(button=2, kind="scenes", scenes=()),
    )
    layout = LAYOUT
    reqs = requirements(s)
    assert "scene.relax" in reqs.entities
    assert "light" in reqs.domains

    problems = validate(s, layout)
    assert any(p.code == "lights_scenes_missing" for p in problems)

    compiled_btns = buttons(s, layout)
    assert any(b["position"] == 1 and b["page"] == 2 for b in compiled_btns)

    acts = page_actions(s, layout, Inputs())
    assert button_id(1, 2) in acts
    assert button_id(2, 2) not in acts
