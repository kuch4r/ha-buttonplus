"""The input collector follows a weather entity's finest forecast."""

import pytest
from homeassistant.components.weather import Forecast as HAForecast
from homeassistant.components.weather import WeatherEntity, WeatherEntityFeature
from homeassistant.const import UnitOfSpeed, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import setup_test_component_platform

from custom_components.buttonplus.core.inputs import Forecast
from custom_components.buttonplus.core.requirements import Requirements
from custom_components.buttonplus.runtime.input_collector import InputCollector

HOURLY = [{"datetime": "2026-12-13T10:00:00+00:00", "native_temperature": 7.0, "native_wind_speed": 15.0}]
DAILY = [{"datetime": "2026-12-13T00:00:00+00:00", "native_temperature": 9.0, "native_templow": 2.0}]


class FakeWeather(WeatherEntity):
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_wind_speed_unit = UnitOfSpeed.KILOMETERS_PER_HOUR
    _attr_condition = "cloudy"
    _attr_native_temperature = 6.0

    def __init__(self, name: str, features: WeatherEntityFeature) -> None:
        self._attr_name = name
        self._attr_unique_id = name
        self._attr_supported_features = features
        self.hourly: list[HAForecast] | None = HOURLY
        self.daily: list[HAForecast] | None = DAILY

    async def async_forecast_hourly(self) -> list[HAForecast] | None:
        return self.hourly

    async def async_forecast_twice_daily(self) -> list[HAForecast] | None:
        return [{**DAILY[0], "is_daytime": True}]

    async def async_forecast_daily(self) -> list[HAForecast] | None:
        return self.daily


@pytest.fixture
async def collector(hass: HomeAssistant):
    renders: list[None] = []
    collector = InputCollector(hass, lambda: renders.append(None))
    collector.renders = renders
    yield collector
    collector.stop()


async def _weather(hass: HomeAssistant, *entities: FakeWeather) -> None:
    setup_test_component_platform(hass, "weather", list(entities))
    assert await async_setup_component(hass, "weather", {"weather": {"platform": "test"}})
    await hass.async_block_till_done()


F = WeatherEntityFeature


async def test_the_hourly_forecast_is_preferred_and_renders(hass: HomeAssistant, collector) -> None:
    await _weather(hass, FakeWeather("home", F.FORECAST_DAILY | F.FORECAST_HOURLY))
    collector.track(Requirements(forecasts=frozenset({"weather.home"})))
    await hass.async_block_till_done()
    forecast = collector.inputs.forecast("weather.home")
    assert forecast is not None and forecast.kind == "hourly"
    assert forecast.entries[0]["temperature"] == 7.0  # in the entity's units
    assert forecast.entries[0]["wind_speed"] == 15.0
    assert len(collector.renders) == 1


@pytest.mark.parametrize(
    ("features", "kind"),
    [(F.FORECAST_DAILY | F.FORECAST_TWICE_DAILY, "twice_daily"), (F.FORECAST_DAILY, "daily")],
)
async def test_otherwise_the_finest_kind_offered(hass: HomeAssistant, collector, features, kind) -> None:
    await _weather(hass, FakeWeather("home", features))
    collector.track(Requirements(forecasts=frozenset({"weather.home"})))
    await hass.async_block_till_done()
    assert collector.inputs.forecast("weather.home").kind == kind


async def test_an_entity_without_forecasts_has_none(hass: HomeAssistant, collector) -> None:
    await _weather(hass, FakeWeather("home", WeatherEntityFeature(0)))
    collector.track(Requirements(forecasts=frozenset({"weather.home"})))
    await hass.async_block_till_done()
    assert collector.inputs.forecast("weather.home") is None


async def test_a_new_forecast_renders_and_a_withdrawn_one_is_dropped(hass: HomeAssistant, collector) -> None:
    entity = FakeWeather("home", F.FORECAST_HOURLY)
    await _weather(hass, entity)
    collector.track(Requirements(forecasts=frozenset({"weather.home"})))
    await hass.async_block_till_done()
    entity.hourly = [{**HOURLY[0], "native_temperature": 11.0}]
    await entity.async_update_listeners(None)
    await hass.async_block_till_done()
    assert collector.inputs.forecast("weather.home").entries[0]["temperature"] == 11.0
    entity.hourly = None
    await entity.async_update_listeners(None)
    assert collector.inputs.forecast("weather.home") is None


async def test_an_entity_that_loads_later_is_followed_then(hass: HomeAssistant, collector) -> None:
    collector.track(Requirements(forecasts=frozenset({"weather.home"})))
    assert collector.inputs.forecast("weather.home") is None
    await _weather(hass, FakeWeather("home", F.FORECAST_DAILY))
    await hass.async_block_till_done()
    assert collector.inputs.forecast("weather.home") == Forecast(
        "daily", ({"datetime": DAILY[0]["datetime"], "temperature": 9.0, "templow": 2.0},)
    )


async def test_retracking_ends_the_subscription(hass: HomeAssistant, collector) -> None:
    entity = FakeWeather("home", F.FORECAST_HOURLY)
    await _weather(hass, entity)
    collector.track(Requirements(forecasts=frozenset({"weather.home"})))
    await hass.async_block_till_done()
    collector.track(Requirements())
    assert collector.inputs.forecast("weather.home") is None
    assert not entity._forecast_listeners["hourly"]  # noqa: SLF001
