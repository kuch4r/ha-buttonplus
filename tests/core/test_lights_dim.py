"""Tests for Step 4.3: Lights Dim +/- with relative steps and repeat while held."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from custom_components.buttonplus.core.actions import CallService, SetLocal
from custom_components.buttonplus.core.compiler import requirements, validate
from custom_components.buttonplus.core.features.lights import DIM_REPEAT_INTERVAL, LIGHTS
from custom_components.buttonplus.core.inputs import Inputs
from custom_components.buttonplus.core.layout import Layout, Module, ModuleType
from custom_components.buttonplus.core.presses import (
    PressInput,
    page_actions,
    page_repeat_actions,
    route,
)
from custom_components.buttonplus.core.settings import (
    DeviceSettings,
    FeaturePage,
    General,
    HomeSettings,
    LightButton,
    LightsSettings,
)
from custom_components.buttonplus.core.topics import Press, button_id

NOW = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)
LAYOUT = Layout(
    (
        Module(1, ModuleType.BAR),
        Module(2, ModuleType.BAR),
        Module(3, ModuleType.DISPLAY),
    )
)


def _settings(
    *light_buttons: LightButton, dim_entity: str = "light.room", dim_step: int = 10
) -> DeviceSettings:
    return DeviceSettings(
        general=General(),
        home=HomeSettings(),
        pages=(
            FeaturePage(
                id="lights",
                type="lights",
                config=LightsSettings(dim_entity=dim_entity, dim_step=dim_step, buttons=light_buttons),
            ),
        ),
    )


def test_dim_up_and_down_emit_relative_brightness_step_pct() -> None:
    cfg = LightsSettings(
        dim_entity="light.room",
        dim_step=15,
        buttons=(
            LightButton(button=1, kind="dim_up"),
            LightButton(button=2, kind="dim_down"),
        ),
    )
    up = LIGHTS.on_press(cfg, "lights", 1, Inputs(), None, now=NOW)
    assert up == [
        SetLocal(
            "lights",
            {"last_entity": "light.room", "last_light": "light.room", "last_dim_at": NOW.isoformat()},
        ),
        CallService("light", "turn_on", "light.room", {"brightness_step_pct": 15}),
    ]

    down = LIGHTS.on_press(cfg, "lights", 2, Inputs(), None, now=NOW)
    assert down == [
        SetLocal(
            "lights",
            {"last_entity": "light.room", "last_light": "light.room", "last_dim_at": NOW.isoformat()},
        ),
        CallService("light", "turn_on", "light.room", {"brightness_step_pct": -15}),
    ]


def test_dim_repeat_throttles_fast_longpress_events() -> None:
    s = _settings(
        LightButton(button=1, kind="dim_up"),
        LightButton(button=2, kind="dim_down"),
        dim_entity="light.room",
        dim_step=10,
    )
    btn = button_id(1, 2)

    # Initial click acts immediately
    click_acts = route(
        PressInput(
            button=btn,
            event=Press.CLICK,
            page=2,
            nav={},
            order=(1, 2),
            actions=page_actions(s, LAYOUT, Inputs(), None, now=NOW),
            repeat_actions=page_repeat_actions(s, LAYOUT, Inputs(), None, now=NOW),
        )
    )
    assert len(click_acts) == 2
    assert click_acts[1] == CallService("light", "turn_on", "light.room", {"brightness_step_pct": 10})
    local = {"lights": click_acts[0].value}  # type: ignore[union-attr]

    # 20ms later (typical Button+ longpress burst) -> throttled
    t_fast = NOW + timedelta(milliseconds=20)
    fast_acts = route(
        PressInput(
            button=btn,
            event=Press.LONG,
            page=2,
            nav={},
            order=(1, 2),
            actions=page_actions(s, LAYOUT, Inputs(), local, now=t_fast),
            repeat_actions=page_repeat_actions(s, LAYOUT, Inputs(), local, now=t_fast),
        )
    )
    assert fast_acts == []

    # After DIM_REPEAT_INTERVAL -> repeats!
    t_next = NOW + DIM_REPEAT_INTERVAL
    rep_acts = route(
        PressInput(
            button=btn,
            event=Press.LONG,
            page=2,
            nav={},
            order=(1, 2),
            actions=page_actions(s, LAYOUT, Inputs(), local, now=t_next),
            repeat_actions=page_repeat_actions(s, LAYOUT, Inputs(), local, now=t_next),
        )
    )
    assert len(rep_acts) == 2
    assert rep_acts[1] == CallService("light", "turn_on", "light.room", {"brightness_step_pct": 10})


def test_longpress_never_repeats_scene_or_light_toggle_or_when_screen_off() -> None:
    s = _settings(
        LightButton(button=1, kind="dim_up"),
        LightButton(button=2, kind="light", entity="light.island"),
        LightButton(button=3, kind="scenes", scenes=("scene.a",)),
    )
    reps = page_repeat_actions(s, LAYOUT, Inputs(), None, now=NOW)
    assert button_id(1, 2) in reps
    assert button_id(2, 2) not in reps
    assert button_id(3, 2) not in reps

    # Screen off suppresses repeat too
    assert (
        route(
            PressInput(
                button=button_id(1, 2),
                event=Press.LONG,
                page=2,
                nav={},
                order=(1, 2),
                screen_off=True,
                repeat_actions=reps,
            )
        )
        == []
    )


def test_dim_validation_and_requirements() -> None:
    s = _settings(LightButton(button=1, kind="dim_up"), dim_entity="")
    problems = validate(s, LAYOUT)
    assert any(p.code == "lights_dim_entity_missing" for p in problems)

    s_ok = _settings(LightButton(button=1, kind="dim_up"), dim_entity="light.room")
    assert validate(s_ok, LAYOUT) == []
    assert "light.room" in requirements(s_ok).entities
