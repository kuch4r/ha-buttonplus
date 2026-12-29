"""Thermostat feature: status derivation, planning, rendering and presses. No HA imports."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Any

from ..inputs import Inputs
from ..layout import Layout
from ..plan import ItemPlan, PagePlan, Problem
from ..requirements import Requirements
from ..settings import ThermostatSettings

DEFAULT_VACATION_PRESETS: tuple[str, ...] = ("away",)
_NO_STATE = ("unavailable", "unknown")
_WINDOW_OPEN_STATES = frozenset({"on", "open"})
PLACEHOLDER = "--"
BUTTON_LABELS: dict[str, str] = {"up": "+", "down": "-", "power": "On/Off", "mode": "Mode"}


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
                round=1,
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

    def render_slots(self, config: ThermostatSettings, inputs: Inputs) -> dict[str, str]:
        climate = inputs.state(config.entity)
        live = climate if climate is not None and climate.state not in _NO_STATE else None
        status = derive_status(
            config.entity,
            inputs,
            window_sensors=config.window_sensors,
            vacation_presets=config.vacation_presets,
        )
        values: dict[str, str] = {
            "current": _format_number(live.attributes.get("current_temperature") if live else None, 1),
            "target": _format_target(live.attributes if live else None),
            "status": STATUS_LABELS[status] if status is not None else PLACEHOLDER,
        }
        if config.pm25_entity:
            values["pm25"] = _pm25_number(config.pm25_entity, inputs)
        if config.co2_entity:
            values["co2"] = _sensor_number(config.co2_entity, inputs, 0)
        return values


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
