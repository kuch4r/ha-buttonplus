"""Tests for Step 4.4: Lights screen (last touched light / active scene)."""

from __future__ import annotations

from datetime import UTC, datetime

from custom_components.buttonplus.core.compiler import display_items, slot_map
from custom_components.buttonplus.core.features.lights import LIGHTS
from custom_components.buttonplus.core.inputs import EntityState, Inputs
from custom_components.buttonplus.core.layout import Layout, Module, ModuleType
from custom_components.buttonplus.core.render import render
from custom_components.buttonplus.core.settings import (
    DeviceSettings,
    FeaturePage,
    General,
    HomeSettings,
    LightButton,
    LightsSettings,
)
from custom_components.buttonplus.core.topics import Topics

NOW = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)
TOPICS = Topics("btn_kitchen")
LAYOUT = Layout(
    (
        Module(1, ModuleType.BAR),
        Module(2, ModuleType.BAR),
        Module(3, ModuleType.DISPLAY),
    )
)
NO_DISPLAY_LAYOUT = Layout((Module(1, ModuleType.BAR), Module(2, ModuleType.BAR)))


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


def test_lights_plan_creates_two_items_with_display_and_none_without() -> None:
    cfg = LightsSettings()
    assert len(LIGHTS.plan(cfg, LAYOUT).items) == 2
    assert LIGHTS.plan(cfg, NO_DISPLAY_LAYOUT).items == ()


def test_lights_screen_renders_last_touched_light_and_brightness_pct() -> None:
    s = _settings(
        LightButton(button=1, kind="light", entity="light.island"),
        dim_entity="light.room",
    )
    slots = slot_map(s, LAYOUT)
    assert "lights/title" in slots
    assert "lights/detail" in slots
    assert any(item["page"] == 2 for item in display_items(s, LAYOUT))

    inp = Inputs(
        states={
            "light.island": EntityState("on", {"friendly_name": "Island", "brightness": 191}),
            "light.room": EntityState("off", {"friendly_name": "Room"}),
        }
    )
    r = render(s, LAYOUT, TOPICS, NOW, inp, local={"lights": {"last_entity": "light.island"}})
    assert r.desired[TOPICS.item_value_set(slots["lights/title"])].strip() == "Island"
    assert r.desired[TOPICS.item_value_set(slots["lights/detail"])].strip() == "75%"


def test_lights_screen_renders_active_scene_and_falls_back_when_cleared() -> None:
    s = _settings(
        LightButton(button=1, kind="scenes", scenes=("scene.dinner",)),
        dim_entity="light.room",
    )
    slots = slot_map(s, LAYOUT)
    inp = Inputs(
        states={
            "scene.dinner": EntityState("ok", {"friendly_name": "Dinner"}),
            "light.room": EntityState("off", {"friendly_name": "Room"}),
        }
    )

    # Active scene shown on screen
    r_scene = render(
        s,
        LAYOUT,
        TOPICS,
        NOW,
        inp,
        local={"lights": {"active_scene": "scene.dinner", "last_entity": "scene.dinner"}},
    )
    assert r_scene.desired[TOPICS.item_value_set(slots["lights/title"])].strip() == "Dinner"
    assert r_scene.desired[TOPICS.item_value_set(slots["lights/detail"])].strip() == "Scene"

    # Once active scene clears, falls back to dim_entity ("Room" / "Off")
    r_fallback = render(
        s,
        LAYOUT,
        TOPICS,
        NOW,
        inp,
        local={"lights": {"last_entity": "scene.dinner"}},
    )
    assert r_fallback.desired[TOPICS.item_value_set(slots["lights/title"])].strip() == "Room"
    assert r_fallback.desired[TOPICS.item_value_set(slots["lights/detail"])].strip() == "Off"


def test_lights_screen_handles_on_without_brightness_and_unavailable() -> None:
    cfg = LightsSettings(dim_entity="light.strip")
    on_no_bri = Inputs(states={"light.strip": EntityState("on", {"friendly_name": "Strip"})})
    assert LIGHTS.render_slots(cfg, on_no_bri) == {"title": "Strip", "detail": "On"}

    unavail = Inputs(states={"light.strip": EntityState("unavailable", {"friendly_name": "Strip"})})
    assert LIGHTS.render_slots(cfg, unavail) == {"title": "Strip", "detail": "--"}

    empty_cfg = LightsSettings()
    assert LIGHTS.render_slots(empty_cfg, Inputs()) == {"title": "Lights", "detail": ""}


def test_lights_screen_preserves_last_light_ignores_removed_and_falls_back_on_undrawable_name() -> None:
    cfg = LightsSettings(
        dim_entity="light.room",
        buttons=(
            LightButton(button=1, kind="light", entity="light.island"),
            LightButton(button=2, kind="scenes", scenes=("scene.dinner",)),
        ),
    )
    inp = Inputs(
        states={
            "light.island": EntityState("on", {"friendly_name": "💡💡", "brightness": 128}),
            "light.room": EntityState("off", {"friendly_name": "Room"}),
            "scene.dinner": EntityState("ok", {"friendly_name": "Dinner"}),
        }
    )
    # After scene clears, falls back to last_light (light.island) and falls back to slug for emoji-only name
    slots = LIGHTS.render_slots(
        cfg, inp, local={"last_entity": "scene.dinner", "last_light": "light.island"}
    )
    assert slots == {"title": "Island", "detail": "50%"}

    # Removed light in local state is ignored, falling back to dim_entity
    slots_removed = LIGHTS.render_slots(
        cfg, inp, local={"last_entity": "light.deleted", "last_light": "light.deleted"}
    )
    assert slots_removed == {"title": "Room", "detail": "Off"}
