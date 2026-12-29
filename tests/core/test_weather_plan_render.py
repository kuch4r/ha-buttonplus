"""Step 3.6: Weather feature settings, plan, validation, requirements, and render."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from custom_components.buttonplus.core.compiler import display_items, requirements, slot_map, validate
from custom_components.buttonplus.core.inputs import EntityState, Forecast, Inputs
from custom_components.buttonplus.core.layout import Layout, parse_layout
from custom_components.buttonplus.core.render import PLACEHOLDER, render
from custom_components.buttonplus.core.requirements import Requirements
from custom_components.buttonplus.core.settings import (
    DeviceSettings,
    FeaturePage,
    SettingsError,
    WeatherSettings,
    default_settings,
)
from custom_components.buttonplus.core.topics import Topics
from tests.common import load_device_config

LAYOUT = parse_layout(load_device_config("reference_3.1.9-V2")["info"])
TOPICS = Topics("btn_kitchen")
NOW = datetime(2026, 4, 21, 10, 0, tzinfo=UTC)


def _weather_page(
    page_id: str = "weather-1",
    *,
    entity: str = "weather.home",
    temperature_entity: str = "",
    rain_threshold: int = 50,
) -> FeaturePage:
    return FeaturePage(
        id=page_id,
        type="weather",
        config=WeatherSettings(
            entity=entity,
            temperature_entity=temperature_entity,
            rain_threshold=rain_threshold,
        ),
    )


def _with_weather(*pages: FeaturePage) -> DeviceSettings:
    base = default_settings()
    return DeviceSettings(general=base.general, home=base.home, pages=pages)


def test_weather_settings_round_trip_and_validation() -> None:
    page = _weather_page("w1", entity="weather.home", temperature_entity="sensor.outdoor", rain_threshold=60)
    settings = _with_weather(page)
    assert DeviceSettings.from_dict(settings.to_dict()) == settings

    with pytest.raises(SettingsError):
        WeatherSettings.from_dict({"entity": "weather.home", "rain_threshold": 101})
    with pytest.raises(SettingsError):
        WeatherSettings.from_dict({"entity": "weather.home", "rain_threshold": -1})


def test_weather_requirements_and_validation() -> None:
    settings = _with_weather(_weather_page("w1", entity="weather.home", temperature_entity="sensor.out"))
    reqs = requirements(settings)
    assert "weather.home" in reqs.entities
    assert "sensor.out" in reqs.entities
    assert reqs.forecasts == frozenset({"weather.home"})
    assert validate(settings, LAYOUT) == []

    missing = _with_weather(_weather_page("w1", entity=""))
    assert any(p.code == "missing_entity" for p in validate(missing, LAYOUT))

    no_screen = Layout(modules=())
    assert any(p.code == "no_display" for p in validate(settings, no_screen))
    assert isinstance(reqs, Requirements)


def test_weather_plan_compiles_two_columns_and_top_line() -> None:
    settings = _with_weather(_weather_page("w1"))
    page2_items = [item for item in display_items(settings, LAYOUT) if item["page"] == 2]
    assert len(page2_items) == 7
    slots = slot_map(settings, LAYOUT)
    for slot in (
        "w1/current",
        "w1/today_condition",
        "w1/today_temps",
        "w1/today_rain",
        "w1/tomorrow_condition",
        "w1/tomorrow_temps",
        "w1/tomorrow_rain",
    ):
        assert slot in slots


def test_weather_renders_twice_daily_forecast_with_night_min_and_probability() -> None:
    settings = _with_weather(
        _weather_page("w1", entity="weather.home", temperature_entity="sensor.outdoor", rain_threshold=50)
    )
    slots = slot_map(settings, LAYOUT)
    inputs = Inputs(
        states={
            "weather.home": EntityState("partlycloudy", {"temperature": 14.0}),
            "sensor.outdoor": EntityState("15.44", {}),
        },
        forecasts={
            "weather.home": Forecast(
                kind="twice_daily",
                entries=(
                    {
                        "datetime": "2026-04-21T08:00:00+00:00",
                        "is_daytime": True,
                        "condition": "rainy",
                        "temperature": 18.2,
                        "precipitation_probability": 70,
                        "precipitation": 3.5,
                    },
                    {
                        "datetime": "2026-04-21T20:00:00+00:00",
                        "is_daytime": False,
                        "condition": "cloudy",
                        "temperature": 8.6,
                        "precipitation_probability": 20,
                    },
                    {
                        "datetime": "2026-04-22T08:00:00+00:00",
                        "is_daytime": True,
                        "condition": "sunny",
                        "temperature": 21.4,
                        "precipitation_probability": 10,
                    },
                    {
                        "datetime": "2026-04-22T20:00:00+00:00",
                        "is_daytime": False,
                        "condition": "clear-night",
                        "temperature": 10.1,
                        "precipitation_probability": 5,
                    },
                ),
            )
        },
    )
    desired = render(settings, LAYOUT, TOPICS, NOW, inputs).desired
    assert desired[TOPICS.item_value_set(slots["w1/current"])].strip() == "15.4"
    assert desired[TOPICS.item_value_set(slots["w1/today_condition"])] == "Rainy"
    assert desired[TOPICS.item_value_set(slots["w1/today_temps"])] == "18/9"
    assert desired[TOPICS.item_value_set(slots["w1/today_rain"])] == "Yes 70%"
    assert desired[TOPICS.item_value_set(slots["w1/tomorrow_condition"])] == "Sunny"
    assert desired[TOPICS.item_value_set(slots["w1/tomorrow_temps"])] == "21/10"
    assert desired[TOPICS.item_value_set(slots["w1/tomorrow_rain"])] == "No 10%"


def test_weather_renders_daily_templow_and_rain_amount_fallback_without_probability() -> None:
    settings = _with_weather(_weather_page("w1", entity="weather.home"))
    slots = slot_map(settings, LAYOUT)
    inputs = Inputs(
        states={"weather.home": EntityState("cloudy", {"temperature": 12.6})},
        forecasts={
            "weather.home": Forecast(
                kind="daily",
                entries=(
                    {
                        "datetime": "2026-04-21T00:00:00+00:00",
                        "condition": "pouring",
                        "temperature": 16.0,
                        "templow": 7.4,
                        "precipitation": 4.2,
                    },
                    {
                        "datetime": "2026-04-22T00:00:00+00:00",
                        "condition": "cloudy",
                        "temperature": 17.0,
                        "templow": 8.0,
                        "precipitation": 0.0,
                    },
                ),
            )
        },
    )
    desired = render(settings, LAYOUT, TOPICS, NOW, inputs).desired
    assert desired[TOPICS.item_value_set(slots["w1/current"])].strip() == "12.6"
    assert desired[TOPICS.item_value_set(slots["w1/today_temps"])] == "16/7"
    assert desired[TOPICS.item_value_set(slots["w1/today_rain"])] == "Yes 4.2"
    assert desired[TOPICS.item_value_set(slots["w1/tomorrow_temps"])] == "17/8"
    assert desired[TOPICS.item_value_set(slots["w1/tomorrow_rain"])] == "No"


def test_weather_renders_placeholders_when_unavailable() -> None:
    settings = _with_weather(_weather_page("w1", entity="weather.home"))
    slots = slot_map(settings, LAYOUT)
    desired = render(settings, LAYOUT, TOPICS, NOW, Inputs()).desired
    for slot in (
        "w1/current",
        "w1/today_condition",
        "w1/today_temps",
        "w1/today_rain",
        "w1/tomorrow_condition",
        "w1/tomorrow_temps",
        "w1/tomorrow_rain",
    ):
        assert desired[TOPICS.item_value_set(slots[slot])].strip() == PLACEHOLDER


def test_twice_daily_night_only_entry_does_not_reuse_low_as_day_high() -> None:
    settings = _with_weather(_weather_page("w1", entity="weather.home"))
    slots = slot_map(settings, LAYOUT)
    inputs = Inputs(
        states={"weather.home": EntityState("clear-night", {"temperature": 10.0})},
        forecasts={
            "weather.home": Forecast(
                kind="twice_daily",
                entries=(
                    {
                        "datetime": "2026-04-21T20:00:00+00:00",
                        "is_daytime": False,
                        "condition": "clear-night",
                        "temperature": 8.0,
                        "precipitation_probability": 10,
                    },
                ),
            )
        },
    )
    desired = render(settings, LAYOUT, TOPICS, NOW, inputs).desired
    assert desired[TOPICS.item_value_set(slots["w1/today_temps"])] == "--/8"
