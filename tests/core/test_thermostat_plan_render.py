"""Step 3.2: Thermostat settings, plan, compilation, golden file, and render."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from custom_components.buttonplus.core.compiler import (
    Problem,
    buttons,
    display_items,
    referenced_entities,
    requirements,
    slot_map,
    validate,
)
from custom_components.buttonplus.core.inputs import EntityState, Inputs
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.navigation import pages as nav_pages
from custom_components.buttonplus.core.render import PLACEHOLDER, render
from custom_components.buttonplus.core.settings import (
    DeviceSettings,
    FeaturePage,
    SettingsError,
    ThermostatButtons,
    ThermostatSettings,
    default_settings,
)
from custom_components.buttonplus.core.topics import Topics
from tests.common import FIXTURES, load_device_config

LAYOUT = parse_layout(load_device_config("reference_3.1.9-V2")["info"])
TOPICS = Topics("btn_kitchen")
NOW = datetime(2026, 12, 29, 18, 0, tzinfo=UTC)


def _with_thermostats(*pages: FeaturePage) -> DeviceSettings:
    base = default_settings()
    return DeviceSettings(general=base.general, home=base.home, pages=pages)


def _thermostat_page(
    page_id: str = "thermo-1",
    *,
    entity: str = "climate.kitchen",
    pm25_entity: str = "",
    co2_entity: str = "",
    window_sensors: tuple[str, ...] = (),
    buttons_cfg: ThermostatButtons | None = None,
) -> FeaturePage:
    return FeaturePage(
        id=page_id,
        type="thermostat",
        config=ThermostatSettings(
            entity=entity,
            pm25_entity=pm25_entity,
            co2_entity=co2_entity,
            window_sensors=window_sensors,
            buttons=buttons_cfg or ThermostatButtons(),
        ),
    )


def test_thermostat_settings_round_trip_through_dict() -> None:
    page = _thermostat_page(
        "kitchen-heat",
        pm25_entity="sensor.pm25",
        co2_entity="sensor.co2",
        window_sensors=("binary_sensor.window",),
        buttons_cfg=ThermostatButtons(up=5, down=6, power=7, mode=8),
    )
    settings = _with_thermostats(page)
    assert DeviceSettings.from_dict(settings.to_dict()) == settings


def test_settings_without_pages_key_still_load() -> None:
    data = default_settings().to_dict()
    data.pop("pages", None)
    assert DeviceSettings.from_dict(data).pages == ()


def test_malformed_thermostat_settings_refused() -> None:
    with pytest.raises(SettingsError):
        ThermostatButtons.from_dict({"up": 5, "down": 5})
    with pytest.raises(SettingsError):
        ThermostatSettings.from_dict({"entity": "climate.a", "step": 0})
    with pytest.raises(SettingsError):
        DeviceSettings.from_dict(
            {**default_settings().to_dict(), "pages": [{"id": "home", "type": "thermostat", "config": {}}]}
        )
    with pytest.raises(SettingsError):
        DeviceSettings.from_dict(
            {**default_settings().to_dict(), "pages": [{"id": "home/x", "type": "thermostat", "config": {}}]}
        )
    page_dict = _thermostat_page("dup").to_dict()
    with pytest.raises(SettingsError):
        DeviceSettings.from_dict({**default_settings().to_dict(), "pages": [page_dict, page_dict]})


def test_thermostat_golden_display_items() -> None:
    settings = _with_thermostats(
        _thermostat_page(pm25_entity="sensor.kitchen_pm25", co2_entity="sensor.kitchen_co2")
    )
    assert validate(settings, LAYOUT) == []
    golden = json.loads((FIXTURES / "golden" / "thermostat_items.json").read_text(encoding="utf-8"))
    assert display_items(settings, LAYOUT) == golden


def test_thermostat_air_quality_items_are_optional_and_expand_when_alone() -> None:
    base = _with_thermostats(_thermostat_page())
    assert [s for s in slot_map(base, LAYOUT) if s.startswith("thermo-1/")] == [
        "thermo-1/current",
        "thermo-1/target",
        "thermo-1/status",
    ]
    pm_only = _with_thermostats(_thermostat_page(pm25_entity="sensor.pm25"))
    pm_items = [i for i in display_items(pm_only, LAYOUT) if i["page"] == 2]
    assert pm_items[-1]["label"] == "PM2.5" and pm_items[-1]["width"] == 100
    co2_only = _with_thermostats(_thermostat_page(co2_entity="sensor.co2"))
    co2_items = [i for i in display_items(co2_only, LAYOUT) if i["page"] == 2]
    assert co2_items[-1]["label"] == "CO2" and co2_items[-1]["width"] == 100


def test_two_thermostat_pages_compile_to_pages_two_and_three() -> None:
    settings = _with_thermostats(
        _thermostat_page("kitchen", entity="climate.kitchen"),
        _thermostat_page("bedroom", entity="climate.bedroom"),
    )
    assert validate(settings, LAYOUT) == []
    assert nav_pages(settings) == (1, 2, 3)
    slots = slot_map(settings, LAYOUT)
    assert "kitchen/current" in slots and "bedroom/current" in slots
    pages_seen = {i["page"] for i in display_items(settings, LAYOUT)}
    assert pages_seen == {1, 2, 3}


def test_thermostat_requirements_and_referenced_entities() -> None:
    settings = _with_thermostats(
        _thermostat_page(
            entity="climate.kitchen",
            window_sensors=("binary_sensor.w1",),
            pm25_entity="sensor.pm25",
            co2_entity="sensor.co2",
        )
    )
    expected = {"climate.kitchen", "binary_sensor.w1", "sensor.pm25", "sensor.co2"}
    assert requirements(settings).entities == expected
    assert expected <= referenced_entities(settings)


def test_thermostat_validation_reports_missing_entity_and_bad_buttons() -> None:
    settings = _with_thermostats(
        _thermostat_page(
            "t1",
            entity="",
            buttons_cfg=ThermostatButtons(up=3, down=99),  # 3 is nav button, 99 not on layout
        )
    )
    problems = validate(settings, LAYOUT)
    assert Problem("thermostat_entity_missing", "t1") in problems
    assert Problem("thermostat_button_missing", "t1/button/down") in problems
    assert Problem("thermostat_button_on_navigation", "t1/button/up") in problems


def test_thermostat_buttons_compiled_with_labels() -> None:
    settings = _with_thermostats(
        _thermostat_page("t1", buttons_cfg=ThermostatButtons(up=5, down=6, power=7, mode=8))
    )
    page2 = {b["buttonid"]: b["label"] for b in buttons(settings, LAYOUT) if b["page"] == 2}
    assert page2 == {"5-2": "+", "6-2": "-", "7-2": "On/Off", "8-2": "Mode"}


def test_thermostat_render_values_and_placeholders() -> None:
    settings = _with_thermostats(
        _thermostat_page(
            "t1",
            entity="climate.kitchen",
            pm25_entity="sensor.pm25",
            co2_entity="sensor.co2",
        )
    )
    slots = slot_map(settings, LAYOUT)
    inputs = Inputs(
        states={
            "climate.kitchen": EntityState(
                "heat",
                {"current_temperature": 21.46, "temperature": 22.0, "hvac_action": "heating"},
            ),
            "sensor.pm25": EntityState("12.4", {}),
            "sensor.co2": EntityState("645.7", {}),
        }
    )
    desired = render(settings, LAYOUT, TOPICS, NOW, inputs).desired
    assert desired[TOPICS.item_value_set(slots["t1/current"])].strip() == "21.5"
    assert desired[TOPICS.item_value_set(slots["t1/target"])] == "22.0"
    assert desired[TOPICS.item_value_set(slots["t1/status"])].strip() == "Heating"
    assert desired[TOPICS.item_value_set(slots["t1/pm25"])] == "12"
    assert desired[TOPICS.item_value_set(slots["t1/co2"])] == "646"

    # Missing/unavailable states render as placeholder
    empty_desired = render(settings, LAYOUT, TOPICS, NOW, Inputs()).desired
    assert empty_desired[TOPICS.item_value_set(slots["t1/current"])].strip() == PLACEHOLDER
    assert empty_desired[TOPICS.item_value_set(slots["t1/target"])] == PLACEHOLDER
    assert empty_desired[TOPICS.item_value_set(slots["t1/status"])].strip() == PLACEHOLDER
    assert empty_desired[TOPICS.item_value_set(slots["t1/pm25"])] == PLACEHOLDER
    assert empty_desired[TOPICS.item_value_set(slots["t1/co2"])] == PLACEHOLDER


def test_thermostat_renders_range_mode_setpoints() -> None:
    settings = _with_thermostats(_thermostat_page("t1", entity="climate.kitchen"))
    slots = slot_map(settings, LAYOUT)
    inputs = Inputs(
        states={
            "climate.kitchen": EntityState(
                "heat_cool",
                {"current_temperature": 21.0, "target_temp_low": 19.5, "target_temp_high": 23.0},
            )
        }
    )
    desired = render(settings, LAYOUT, TOPICS, NOW, inputs).desired
    assert desired[TOPICS.item_value_set(slots["t1/target"])] == "19.5-23.0"


def test_thermostat_converts_mg_per_m3_pm25_to_micrograms() -> None:
    settings = _with_thermostats(_thermostat_page("t1", entity="climate.kitchen", pm25_entity="sensor.pm25"))
    slots = slot_map(settings, LAYOUT)
    inputs = Inputs(
        states={
            "climate.kitchen": EntityState("heat", {"current_temperature": 21.0, "temperature": 22.0}),
            "sensor.pm25": EntityState("0.035", {"unit_of_measurement": "mg/m³"}),
        }
    )
    desired = render(settings, LAYOUT, TOPICS, NOW, inputs).desired
    assert desired[TOPICS.item_value_set(slots["t1/pm25"])] == "35"
