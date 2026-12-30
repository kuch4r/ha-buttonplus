"""Step 3.3: Thermostat button presses (+, -, Off/On, Mode cycle) and optimistic pending target."""

from __future__ import annotations

from datetime import UTC, datetime

from custom_components.buttonplus.core.actions import CallService, SetLocal
from custom_components.buttonplus.core.features.thermostat import (
    THERMOSTAT,
    reconcile_local,
)
from custom_components.buttonplus.core.inputs import EntityState, Inputs
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.navigation import nav_buttons, pages
from custom_components.buttonplus.core.presses import PressInput, page_actions, route
from custom_components.buttonplus.core.render import render
from custom_components.buttonplus.core.settings import (
    DeviceSettings,
    FeaturePage,
    ThermostatButtons,
    ThermostatSettings,
    default_settings,
)
from custom_components.buttonplus.core.topics import Press, Topics
from tests.common import load_device_config

LAYOUT = parse_layout(load_device_config("reference_3.1.9-V2")["info"])
TOPICS = Topics("btn_kitchen")
NOW = datetime(2026, 12, 29, 18, 0, tzinfo=UTC)
CLIMATE = "climate.kitchen"


def _settings(**kw) -> DeviceSettings:
    base = default_settings()
    cfg = ThermostatSettings(
        entity=CLIMATE,
        step=kw.pop("step", 0.5),
        vacation_presets=kw.pop("vacation_presets", ("away",)),
        buttons=kw.pop("buttons", ThermostatButtons(up=5, down=6, power=7, mode=8)),
        **kw,
    )
    return DeviceSettings(
        general=base.general,
        home=base.home,
        pages=(FeaturePage(id="thermo", type="thermostat", config=cfg),),
    )


def _inputs(state: str = "heat", attrs: dict | None = None) -> Inputs:
    return Inputs(states={CLIMATE: EntityState(state, attrs or {})})


def _press(settings: DeviceSettings, button: str, inputs: Inputs, local: dict | None = None):
    return route(
        PressInput(
            button=button,
            event=Press.CLICK,
            page=2,
            nav=nav_buttons(LAYOUT),
            order=pages(settings),
            actions=page_actions(settings, LAYOUT, inputs, local),
        )
    )


def test_three_fast_up_presses_advance_three_steps_optimistically() -> None:
    settings = _settings(step=0.5)
    inputs = _inputs("heat", {"temperature": 20.0, "min_temp": 5.0, "max_temp": 30.0})
    local: dict = {}

    for expected in (20.5, 21.0, 21.5):
        actions = _press(settings, "5-2", inputs, local)
        assert actions == [
            SetLocal("thermo", {"pending_target": expected, "base_target": 20.0}),
            CallService("climate", "set_temperature", CLIMATE, {"temperature": expected}),
        ]
        local["thermo"] = actions[0].value

    # Render shows the optimistic pending target immediately
    rendered = render(settings, LAYOUT, TOPICS, NOW, inputs, local=local).desired
    assert rendered[TOPICS.item_value_set("2")] == "21.5"


def test_down_press_decrements_and_clamps_to_min_and_max() -> None:
    settings = _settings(step=1.0)
    low = _inputs("heat", {"temperature": 16.5, "min_temp": 16.0, "max_temp": 25.0})
    assert _press(settings, "6-2", low) == [
        SetLocal("thermo", {"pending_target": 16.0, "base_target": 16.5}),
        CallService("climate", "set_temperature", CLIMATE, {"temperature": 16.0}),
    ]
    high = _inputs("heat", {"temperature": 24.5, "min_temp": 16.0, "max_temp": 25.0})
    assert _press(settings, "5-2", high) == [
        SetLocal("thermo", {"pending_target": 25.0, "base_target": 24.5}),
        CallService("climate", "set_temperature", CLIMATE, {"temperature": 25.0}),
    ]


def test_pending_target_dropped_on_confirm_or_unavailable() -> None:
    cfg = _settings().pages[0].config
    local = {"pending_target": 21.5, "base_target": 20.0}
    # Not yet confirmed
    assert reconcile_local(cfg, _inputs("heat", {"temperature": 20.0}), local) == local
    # Intermediate step while rapid presses are in flight stays pending
    assert reconcile_local(cfg, _inputs("heat", {"temperature": 20.5}), local) == local
    # Confirmed by climate state
    assert reconcile_local(cfg, _inputs("heat", {"temperature": 21.5}), local) == {}
    # Rounded by thermostat (e.g. integer-only step) or changed externally drops pending
    assert reconcile_local(cfg, _inputs("heat", {"temperature": 22.0}), local) == {}
    assert reconcile_local(cfg, _inputs("heat", {"temperature": 18.0}), local) == {}
    # Unavailable climate drops pending
    assert reconcile_local(cfg, _inputs("unavailable", {}), local) == {}


def test_power_button_toggles_off_and_on() -> None:
    settings = _settings()
    on_inputs = _inputs("heat", {"hvac_modes": ["off", "heat"]})
    assert _press(settings, "7-2", on_inputs) == [
        CallService("climate", "set_hvac_mode", CLIMATE, {"hvac_mode": "off"})
    ]
    off_inputs = _inputs("off", {"hvac_modes": ["off", "heat"]})
    assert _press(settings, "7-2", off_inputs) == [
        CallService("climate", "set_hvac_mode", CLIMATE, {"hvac_mode": "heat"})
    ]
    off_auto = _inputs("off", {"hvac_modes": ["off", "auto"]})
    assert _press(settings, "7-2", off_auto) == [
        CallService("climate", "set_hvac_mode", CLIMATE, {"hvac_mode": "auto"})
    ]


def test_mode_button_cycles_auto_vacation_off_auto() -> None:
    settings = _settings()
    # Auto/Heating -> Vacation
    auto = _inputs("heat", {"hvac_modes": ["off", "heat"], "preset_mode": "none", "hvac_action": "idle"})
    assert _press(settings, "8-2", auto) == [
        CallService("climate", "set_preset_mode", CLIMATE, {"preset_mode": "away"})
    ]
    # Vacation -> Off
    vacation = _inputs("heat", {"hvac_modes": ["off", "heat"], "preset_mode": "away"})
    assert _press(settings, "8-2", vacation) == [
        CallService("climate", "set_hvac_mode", CLIMATE, {"hvac_mode": "off"})
    ]
    # Off (with stale away preset) -> Auto (turn on + clear preset)
    off = _inputs("off", {"hvac_modes": ["off", "heat"], "preset_mode": "away"})
    assert _press(settings, "8-2", off) == [
        CallService("climate", "set_hvac_mode", CLIMATE, {"hvac_mode": "heat"}),
        CallService("climate", "set_preset_mode", CLIMATE, {"preset_mode": "none"}),
    ]
    # Off (already preset none) -> Auto (just turn on)
    off_clean = _inputs("off", {"hvac_modes": ["off", "heat"], "preset_mode": "none"})
    assert _press(settings, "8-2", off_clean) == [
        CallService("climate", "set_hvac_mode", CLIMATE, {"hvac_mode": "heat"})
    ]


def test_press_when_climate_unavailable_does_nothing() -> None:
    settings = _settings()
    for btn in ("5-2", "6-2", "7-2", "8-2"):
        assert _press(settings, btn, Inputs()) == []
        assert _press(settings, btn, _inputs("unavailable")) == []
    assert THERMOSTAT.on_press(settings.pages[0].config, "thermo", "up", Inputs(), {}) == []


def test_range_mode_steps_both_setpoints_and_reconciles() -> None:
    settings = _settings(step=0.5)
    inputs = _inputs(
        "heat_cool",
        {"target_temp_low": 19.0, "target_temp_high": 22.0, "min_temp": 18.5, "max_temp": 22.5},
    )
    actions = _press(settings, "5-2", inputs)
    assert actions == [
        SetLocal("thermo", {"pending_range": (19.5, 22.5), "base_range": (19.0, 22.0)}),
        CallService(
            "climate", "set_temperature", CLIMATE, {"target_temp_low": 19.5, "target_temp_high": 22.5}
        ),
    ]
    local = {"thermo": actions[0].value}
    rendered = render(settings, LAYOUT, TOPICS, NOW, inputs, local=local).desired
    assert rendered[TOPICS.item_value_set("2")] == "19.5-22.5"
    confirmed = _inputs("heat_cool", {"target_temp_low": 19.5, "target_temp_high": 22.5})
    assert reconcile_local(settings.pages[0].config, confirmed, local["thermo"]) == {}
    # Partial rounding on one bound drops pending_range
    partial = _inputs("heat_cool", {"target_temp_low": 19.0, "target_temp_high": 23.0})
    assert reconcile_local(settings.pages[0].config, partial, local["thermo"]) == {}
    # Switching from range mode to single setpoint drops pending_range
    single = _inputs("heat", {"temperature": 21.0})
    assert reconcile_local(settings.pages[0].config, single, local["thermo"]) == {}
