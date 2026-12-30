"""Thermostat feature: status derivation, planning, rendering and presses. No HA imports."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Any

from ..actions import Action, CallService, SetLocal
from ..compositor import LedLayer, Priority
from ..inputs import EntityState, Inputs
from ..layout import Layout
from ..plan import ItemPlan, PagePlan, Problem
from ..requirements import Requirements
from ..settings import ThermostatSettings

DEFAULT_VACATION_PRESETS: tuple[str, ...] = ("away",)
_NO_STATE = ("unavailable", "unknown")
_WINDOW_OPEN_STATES = frozenset({"on", "open"})
PLACEHOLDER = "--"
BUTTON_LABELS: dict[str, str] = {"up": "+", "down": "-", "power": "On/Off", "mode": "Mode"}
COLOR_HEATING = 0xFF8000
COLOR_OFF = 0xFF0000
COLOR_WINDOW_OPEN = 0x0000FF


class ThermostatStatus(StrEnum):
    OFF = "off"
    WINDOW_OPEN = "window_open"
    VACATION = "vacation"
    HEATING = "heating"
    AUTO = "auto"


STATUS_LABELS: dict[ThermostatStatus, str] = {
    ThermostatStatus.OFF: "Off",
    ThermostatStatus.WINDOW_OPEN: "Window open",
    ThermostatStatus.VACATION: "Vacation",
    ThermostatStatus.HEATING: "Heating",
    ThermostatStatus.AUTO: "Auto",
}


def derive_status(
    climate_entity: str,
    inputs: Inputs,
    *,
    window_sensors: Collection[str] = (),
    vacation_presets: Collection[str] = DEFAULT_VACATION_PRESETS,
) -> ThermostatStatus | None:
    """Derive thermostat status from climate state/attributes and optional window sensors.

    First match wins (SPEC 6.2): Off > Window open > Vacation > Heating > Auto.
    Returns None when the climate entity is missing, unavailable or unknown.
    """
    climate = inputs.state(climate_entity)
    if climate is None or climate.state in _NO_STATE:
        return None
    if climate.state.lower() == "off":
        return ThermostatStatus.OFF
    if _window_open(climate.attributes.get("window_blocked"), window_sensors, inputs):
        return ThermostatStatus.WINDOW_OPEN
    preset = climate.attributes.get("preset_mode")
    if isinstance(preset, str) and preset.lower() in {p.lower() for p in vacation_presets}:
        return ThermostatStatus.VACATION
    action = climate.attributes.get("hvac_action")
    if isinstance(action, str) and action.lower() == "heating":
        return ThermostatStatus.HEATING
    return ThermostatStatus.AUTO


def _window_open(window_blocked: object, window_sensors: Collection[str], inputs: Inputs) -> bool:
    if isinstance(window_blocked, bool):
        if window_blocked:
            return True
    elif isinstance(window_blocked, str) and window_blocked.lower() in ("true", "on", "1"):
        return True
    for sensor_id in window_sensors:
        state = inputs.state(sensor_id)
        if state is not None and state.state.lower() in _WINDOW_OPEN_STATES:
            return True
    return False


class Thermostat:
    type = "thermostat"

    def validate(self, config: ThermostatSettings, layout: Layout) -> list[Problem]:
        problems: list[Problem] = []
        if not config.entity:
            problems.append(Problem("thermostat_entity_missing", ""))
        problems += [
            Problem("thermostat_button_missing", f"button/{role}")
            for role, pos in config.buttons.assigned()
            if pos not in layout.buttons
        ]
        return problems

    def requirements(self, config: ThermostatSettings) -> Requirements:
        entities = {
            e for e in (config.entity, config.pm25_entity, config.co2_entity, *config.window_sensors) if e
        }
        return Requirements(entities=frozenset(entities))

    def plan(self, config: ThermostatSettings, layout: Layout) -> PagePlan:
        items: list[ItemPlan] = [
            ItemPlan(slot="current", x=0, y=0, width=100, fontsize=5, align="center", unit="°", round=1),
            ItemPlan(
                slot="target",
                x=0,
                y=50,
                width=50,
                fontsize=2,
                align="left",
                label="Target",
                unit="°",
            ),
            ItemPlan(slot="status", x=50, y=50, width=50, fontsize=2, align="right"),
        ]
        if config.pm25_entity and config.co2_entity:
            items += [
                ItemPlan(
                    slot="pm25",
                    x=0,
                    y=70,
                    width=50,
                    fontsize=2,
                    align="left",
                    label="PM2.5",
                    unit="ug/m³",
                    round=0,
                ),
                ItemPlan(
                    slot="co2",
                    x=50,
                    y=70,
                    width=50,
                    fontsize=2,
                    align="left",
                    label="CO2",
                    unit="ppm",
                    round=0,
                ),
            ]
        elif config.pm25_entity:
            items.append(
                ItemPlan(
                    slot="pm25",
                    x=0,
                    y=70,
                    width=100,
                    fontsize=2,
                    align="left",
                    label="PM2.5",
                    unit="ug/m³",
                    round=0,
                )
            )
        elif config.co2_entity:
            items.append(
                ItemPlan(
                    slot="co2",
                    x=0,
                    y=70,
                    width=100,
                    fontsize=2,
                    align="left",
                    label="CO2",
                    unit="ppm",
                    round=0,
                )
            )
        return PagePlan(items=tuple(items))

    def render_slots(
        self,
        config: ThermostatSettings,
        inputs: Inputs,
        local: Mapping[str, Any] | None = None,
    ) -> dict[str, str]:
        climate = inputs.state(config.entity)
        live = climate if climate is not None and climate.state not in _NO_STATE else None
        status = derive_status(
            config.entity,
            inputs,
            window_sensors=config.window_sensors,
            vacation_presets=config.vacation_presets,
        )
        pending = local.get("pending_target") if local else None
        pending_range = local.get("pending_range") if local else None
        if pending is not None:
            target = _format_number(pending, 1)
        elif isinstance(pending_range, (list, tuple)) and len(pending_range) == 2:
            target = f"{_format_number(pending_range[0], 1)}-{_format_number(pending_range[1], 1)}"
        else:
            target = _format_target(live.attributes if live else None)
        values: dict[str, str] = {
            "current": _format_number(live.attributes.get("current_temperature") if live else None, 1),
            "target": target,
            "status": STATUS_LABELS[status] if status is not None else PLACEHOLDER,
        }
        if config.pm25_entity:
            values["pm25"] = _pm25_number(config.pm25_entity, inputs)
        if config.co2_entity:
            values["co2"] = _sensor_number(config.co2_entity, inputs, 0)
        return values

    def on_press(
        self,
        config: ThermostatSettings,
        page_ref: str,
        role: str,
        inputs: Inputs,
        local: Mapping[str, Any] | None = None,
    ) -> list[Action]:
        climate = inputs.state(config.entity)
        if climate is None or climate.state in _NO_STATE:
            return []
        if role in ("up", "down"):
            return _step_target(config, page_ref, role, climate, local or {})
        if role == "power":
            mode = _on_mode(climate) if climate.state.lower() == "off" else "off"
            return [CallService("climate", "set_hvac_mode", config.entity, {"hvac_mode": mode})]
        if role == "mode":
            return _cycle_mode(config, climate, inputs)
        return []

    def led_layers(
        self,
        config: ThermostatSettings,
        page_number: int,
        inputs: Inputs,
        layout: Layout,
    ) -> list[LedLayer]:
        status = derive_status(
            config.entity,
            inputs,
            window_sensors=config.window_sensors,
            vacation_presets=config.vacation_presets,
        )
        if status is ThermostatStatus.HEATING:
            return [
                LedLayer(pos, "front", COLOR_HEATING, Priority.FEATURE, page_number)
                for pos in (config.buttons.up, config.buttons.down)
                if pos is not None and pos in layout.buttons
            ]
        if status is ThermostatStatus.OFF:
            pos = config.buttons.power
            if pos is not None and pos in layout.buttons:
                return [LedLayer(pos, "front", COLOR_OFF, Priority.FEATURE, page_number)]
            return []
        if status is ThermostatStatus.WINDOW_OPEN:
            return [
                LedLayer(pos, "wall", COLOR_WINDOW_OPEN, Priority.FEATURE, page_number)
                for pos in layout.buttons
            ]
        return []


def reconcile_local(config: ThermostatSettings, inputs: Inputs, local: Mapping[str, Any]) -> dict[str, Any]:
    """Drop optimistic pending target(s) once confirmed, overridden externally, or unavailable."""
    updated = dict(local)
    pending = _float(updated.get("pending_target"))
    pending_range = updated.get("pending_range")
    if pending is None and pending_range is None:
        return updated
    climate = inputs.state(config.entity)
    if climate is None or climate.state in _NO_STATE:
        for key in ("pending_target", "base_target", "pending_range", "base_range"):
            updated.pop(key, None)
        return updated
    if pending is not None:
        confirmed = _float(climate.attributes.get("temperature"))
        base = _float(updated.get("base_target"))
        if confirmed is None or _target_settled(confirmed, base, pending):
            updated.pop("pending_target", None)
            updated.pop("base_target", None)
    if isinstance(pending_range, (list, tuple)) and len(pending_range) == 2:
        c_low = _float(climate.attributes.get("target_temp_low"))
        c_high = _float(climate.attributes.get("target_temp_high"))
        b_range = updated.get("base_range")
        b_low = _float(b_range[0]) if isinstance(b_range, (list, tuple)) and len(b_range) == 2 else None
        b_high = _float(b_range[1]) if isinstance(b_range, (list, tuple)) and len(b_range) == 2 else None
        p_low, p_high = float(pending_range[0]), float(pending_range[1])
        if (
            c_low is None
            or c_high is None
            or (abs(c_low - p_low) < 1e-6 and abs(c_high - p_high) < 1e-6)
            or _target_diverged(c_low, b_low, p_low)
            or _target_diverged(c_high, b_high, p_high)
        ):
            updated.pop("pending_range", None)
            updated.pop("base_range", None)
    return updated


def _target_diverged(confirmed: float, base: float | None, pending: float) -> bool:
    if base is None or abs(confirmed - base) < 1e-6 or abs(confirmed - pending) < 1e-6:
        return False
    lo, hi = (base, pending) if base <= pending else (pending, base)
    return confirmed < lo - 1e-6 or confirmed > hi + 1e-6


def _target_settled(confirmed: float, base: float | None, pending: float) -> bool:
    return abs(confirmed - pending) < 1e-6 or _target_diverged(confirmed, base, pending)


def _step_target(
    config: ThermostatSettings,
    page_ref: str,
    role: str,
    climate: EntityState,
    local: Mapping[str, Any],
) -> list[Action]:
    live_temp = _float(climate.attributes.get("temperature"))
    base = _float(local.get("pending_target"))
    if base is None:
        base = live_temp
    delta = config.step if role == "up" else -config.step
    min_temp = _float(climate.attributes.get("min_temp"))
    max_temp = _float(climate.attributes.get("max_temp"))
    if base is not None:
        target = round(base + delta, 4)
        if min_temp is not None:
            target = max(min_temp, target)
        if max_temp is not None:
            target = min(max_temp, target)
        origin = local.get("base_target") if "pending_target" in local else live_temp
        return [
            SetLocal(page_ref, {**local, "pending_target": target, "base_target": origin}),
            CallService("climate", "set_temperature", config.entity, {"temperature": target}),
        ]
    return _step_range(config, page_ref, delta, climate, local, min_temp, max_temp)


def _step_range(
    config: ThermostatSettings,
    page_ref: str,
    delta: float,
    climate: EntityState,
    local: Mapping[str, Any],
    min_temp: float | None,
    max_temp: float | None,
) -> list[Action]:
    live_low = _float(climate.attributes.get("target_temp_low"))
    live_high = _float(climate.attributes.get("target_temp_high"))
    p_range = local.get("pending_range")
    if isinstance(p_range, (list, tuple)) and len(p_range) == 2:
        low, high = float(p_range[0]), float(p_range[1])
    elif live_low is not None and live_high is not None:
        low, high = live_low, live_high
    else:
        return []
    if min_temp is not None:
        delta = max(delta, min_temp - low)
    if max_temp is not None:
        delta = min(delta, max_temp - high)
    new_low = round(low + delta, 4)
    new_high = round(high + delta, 4)
    origin = local.get("base_range") if "pending_range" in local else (live_low, live_high)
    return [
        SetLocal(page_ref, {**local, "pending_range": (new_low, new_high), "base_range": origin}),
        CallService(
            "climate",
            "set_temperature",
            config.entity,
            {"target_temp_low": new_low, "target_temp_high": new_high},
        ),
    ]


def _on_mode(climate: EntityState) -> str:
    modes = climate.attributes.get("hvac_modes") or ()
    for preferred in ("heat", "auto"):
        if preferred in modes:
            return preferred
    for mode in modes:
        if isinstance(mode, str) and mode.lower() != "off":
            return mode
    return "heat"


def _cycle_mode(config: ThermostatSettings, climate: EntityState, inputs: Inputs) -> list[Action]:
    """Cycle Auto -> Vacation -> Off -> Auto."""
    status = derive_status(
        config.entity,
        inputs,
        window_sensors=config.window_sensors,
        vacation_presets=config.vacation_presets,
    )
    if status is ThermostatStatus.OFF:
        actions: list[Action] = [
            CallService("climate", "set_hvac_mode", config.entity, {"hvac_mode": _on_mode(climate)})
        ]
        preset = climate.attributes.get("preset_mode")
        if isinstance(preset, str) and preset.lower() in {p.lower() for p in config.vacation_presets}:
            actions.append(CallService("climate", "set_preset_mode", config.entity, {"preset_mode": "none"}))
        return actions
    if status is ThermostatStatus.VACATION:
        return [CallService("climate", "set_hvac_mode", config.entity, {"hvac_mode": "off"})]
    vacation = config.vacation_presets[0] if config.vacation_presets else "away"
    return [CallService("climate", "set_preset_mode", config.entity, {"preset_mode": vacation})]


def _float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if Decimal(str(number)).is_finite() else None


def _format_target(attributes: Mapping[str, Any] | None) -> str:
    if attributes is None:
        return PLACEHOLDER
    single = _format_number(attributes.get("temperature"), 1)
    if single != PLACEHOLDER:
        return single
    low = _format_number(attributes.get("target_temp_low"), 1)
    high = _format_number(attributes.get("target_temp_high"), 1)
    if low != PLACEHOLDER and high != PLACEHOLDER:
        return f"{low}-{high}"
    return low if low != PLACEHOLDER else high


_MG_PER_M3 = frozenset({"mg/m³", "mg/m3"})


def _pm25_number(entity_id: str, inputs: Inputs) -> str:
    state = inputs.state(entity_id)
    if state is None or state.state in _NO_STATE:
        return PLACEHOLDER
    unit = state.attributes.get("unit_of_measurement")
    scale = 1000 if isinstance(unit, str) and unit.strip().lower() in _MG_PER_M3 else 1
    return _format_number(state.state, 0, scale=scale)


def _sensor_number(entity_id: str, inputs: Inputs, places: int) -> str:
    state = inputs.state(entity_id)
    if state is None or state.state in _NO_STATE:
        return PLACEHOLDER
    return _format_number(state.state, places)


def _format_number(value: Any, places: int, *, scale: int = 1) -> str:
    if value is None or isinstance(value, bool):
        return PLACEHOLDER
    try:
        number = Decimal(str(value))
        if not number.is_finite():
            return PLACEHOLDER
        return str((number * scale).quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP))
    except ArithmeticError:
        return PLACEHOLDER


THERMOSTAT = Thermostat()
