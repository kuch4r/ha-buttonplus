"""Thermostat feature: status derivation, planning, rendering and presses. No HA imports."""

from __future__ import annotations

from collections.abc import Collection
from enum import StrEnum

from ..inputs import Inputs

DEFAULT_VACATION_PRESETS: tuple[str, ...] = ("away",)
_NO_STATE = ("unavailable", "unknown")
_WINDOW_OPEN_STATES = frozenset({"on", "open"})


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
