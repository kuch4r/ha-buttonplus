"""Step 3.1: thermostat status derivation (SPEC 6.2 truth table)."""

from __future__ import annotations

import pytest

from custom_components.buttonplus.core.features.thermostat import (
    DEFAULT_VACATION_PRESETS,
    STATUS_LABELS,
    ThermostatStatus,
    derive_status,
)
from custom_components.buttonplus.core.inputs import EntityState, Inputs

CLIMATE = "climate.kitchen"


def _inputs(
    state: str = "heat",
    attrs: dict | None = None,
    extra: dict[str, EntityState] | None = None,
) -> Inputs:
    states = {CLIMATE: EntityState(state, attrs or {})}
    if extra:
        states.update(extra)
    return Inputs(states=states)


@pytest.mark.parametrize(
    ("state", "attrs", "expected"),
    [
        ("off", {"hvac_action": "off"}, ThermostatStatus.OFF),
        (
            "off",
            {"window_blocked": True, "preset_mode": "away", "hvac_action": "heating"},
            ThermostatStatus.OFF,
        ),
        (
            "heat",
            {"window_blocked": True, "preset_mode": "away", "hvac_action": "heating"},
            ThermostatStatus.WINDOW_OPEN,
        ),
        ("heat", {"window_blocked": True, "hvac_action": "idle"}, ThermostatStatus.WINDOW_OPEN),
        (
            "heat",
            {"window_blocked": False, "preset_mode": "away", "hvac_action": "heating"},
            ThermostatStatus.VACATION,
        ),
        (
            "heat",
            {"window_blocked": False, "preset_mode": "away", "hvac_action": "idle"},
            ThermostatStatus.VACATION,
        ),
        (
            "heat",
            {"window_blocked": False, "preset_mode": "none", "hvac_action": "heating"},
            ThermostatStatus.HEATING,
        ),
        (
            "heat",
            {"window_blocked": False, "preset_mode": "none", "hvac_action": "idle"},
            ThermostatStatus.AUTO,
        ),
        ("auto", {"hvac_action": "idle"}, ThermostatStatus.AUTO),
        ("heat", {}, ThermostatStatus.AUTO),
    ],
)
def test_multisensor_heating_and_spec_truth_table(state, attrs, expected):
    assert derive_status(CLIMATE, _inputs(state, attrs)) is expected


@pytest.mark.parametrize("state", ["unavailable", "unknown"])
def test_unavailable_or_unknown_climate_returns_none(state):
    assert derive_status(CLIMATE, _inputs(state, {"hvac_action": "heating"})) is None


def test_missing_climate_entity_returns_none():
    assert derive_status(CLIMATE, Inputs()) is None


@pytest.mark.parametrize("sensor_state", ["on", "open"])
def test_configured_window_sensor_triggers_window_open(sensor_state):
    inputs = _inputs(
        "heat",
        {"preset_mode": "away", "hvac_action": "heating"},
        {
            "binary_sensor.window_a": EntityState("off", {}),
            "binary_sensor.window_b": EntityState(sensor_state, {}),
        },
    )
    status = derive_status(
        CLIMATE,
        inputs,
        window_sensors=("binary_sensor.window_a", "binary_sensor.window_b"),
    )
    assert status is ThermostatStatus.WINDOW_OPEN


def test_off_beats_configured_window_sensor():
    inputs = _inputs("off", {}, {"binary_sensor.window": EntityState("on", {})})
    assert derive_status(CLIMATE, inputs, window_sensors=("binary_sensor.window",)) is ThermostatStatus.OFF


@pytest.mark.parametrize("sensor_state", ["off", "closed", "unavailable", "unknown"])
def test_closed_or_unavailable_window_sensor_does_not_trigger(sensor_state):
    inputs = _inputs(
        "heat",
        {"hvac_action": "heating"},
        {"binary_sensor.window": EntityState(sensor_state, {})},
    )
    assert (
        derive_status(CLIMATE, inputs, window_sensors=("binary_sensor.window",)) is ThermostatStatus.HEATING
    )


def test_missing_window_sensor_is_ignored():
    inputs = _inputs("heat", {"hvac_action": "heating"})
    assert (
        derive_status(CLIMATE, inputs, window_sensors=("binary_sensor.missing",)) is ThermostatStatus.HEATING
    )


def test_custom_vacation_presets_and_case_insensitivity():
    assert DEFAULT_VACATION_PRESETS == ("away",)
    inputs = _inputs("heat", {"preset_mode": "Holiday", "hvac_action": "idle"})
    assert derive_status(CLIMATE, inputs) is ThermostatStatus.AUTO
    assert derive_status(CLIMATE, inputs, vacation_presets=("holiday", "eco")) is ThermostatStatus.VACATION


def test_empty_vacation_presets_never_matches_vacation():
    inputs = _inputs("heat", {"preset_mode": "away", "hvac_action": "idle"})
    assert derive_status(CLIMATE, inputs, vacation_presets=()) is ThermostatStatus.AUTO


def test_every_status_has_a_display_label():
    for status in ThermostatStatus:
        assert STATUS_LABELS[status]
