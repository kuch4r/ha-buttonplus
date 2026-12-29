"""Weather feature: two-column Today/Tomorrow plan and forecast rendering. No HA imports."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from ..inputs import Forecast, Inputs
from ..layout import Layout
from ..plan import ItemPlan, PagePlan, Problem
from ..requirements import Requirements
from ..settings import WeatherSettings

PLACEHOLDER = "--"
_NO_STATE = ("unavailable", "unknown")

WEATHER_CONDITIONS: dict[str, str] = {
    "clear-night": "Clear",
    "cloudy": "Cloudy",
    "exceptional": "Exceptional",
    "fog": "Fog",
    "hail": "Hail",
    "lightning": "Lightning",
    "lightning-rainy": "Storm",
    "partlycloudy": "Partly cloudy",
    "pouring": "Pouring",
    "rainy": "Rainy",
    "snowy": "Snowy",
    "snowy-rainy": "Sleet",
    "sunny": "Sunny",
    "windy": "Windy",
    "windy-variant": "Windy",
}


class Weather:
    """Two-column Today/Tomorrow weather page with top-line current temperature."""

    def validate(self, config: WeatherSettings, layout: Layout) -> list[Problem]:
        problems: list[Problem] = []
        if not layout.has_display:
            problems.append(Problem("no_display", "page"))
        if not config.entity:
            problems.append(Problem("missing_entity", "entity"))
        return problems

    def requirements(self, config: WeatherSettings) -> Requirements:
        entities = {e for e in (config.entity, config.temperature_entity) if e}
        forecasts = frozenset({config.entity}) if config.entity else frozenset()
        return Requirements(entities=frozenset(entities), forecasts=forecasts)

    def plan(self, config: WeatherSettings, layout: Layout) -> PagePlan:
        return PagePlan(
            items=(
                ItemPlan(slot="current", x=0, y=0, width=100, fontsize=4, align="center", unit="°"),
                ItemPlan(
                    slot="today_condition", x=0, y=40, width=50, fontsize=2, align="left", label="Today"
                ),
                ItemPlan(slot="today_temps", x=0, y=60, width=50, fontsize=2, align="left", unit="°"),
                ItemPlan(slot="today_rain", x=0, y=80, width=50, fontsize=2, align="left", label="Rain"),
                ItemPlan(
                    slot="tomorrow_condition",
                    x=50,
                    y=40,
                    width=50,
                    fontsize=2,
                    align="left",
                    label="Tomorrow",
                ),
                ItemPlan(slot="tomorrow_temps", x=50, y=60, width=50, fontsize=2, align="left", unit="°"),
                ItemPlan(slot="tomorrow_rain", x=50, y=80, width=50, fontsize=2, align="left", label="Rain"),
            )
        )

    def render_slots(self, config: WeatherSettings, inputs: Inputs, now: datetime) -> dict[str, str]:
        weather_state = inputs.state(config.entity)
        live_weather = (
            weather_state if weather_state is not None and weather_state.state not in _NO_STATE else None
        )
        forecast = inputs.forecast(config.entity)
        today = now.date()
        tomorrow = (now + timedelta(days=1)).date()

        t_cond, t_temps, t_rain = _day_slots(
            forecast,
            today,
            config.rain_threshold,
            now,
            fallback_condition=live_weather.state if live_weather else None,
        )
        n_cond, n_temps, n_rain = _day_slots(forecast, tomorrow, config.rain_threshold, now)
        return {
            "current": _current_temp(config, inputs, live_weather),
            "today_condition": t_cond,
            "today_temps": t_temps,
            "today_rain": t_rain,
            "tomorrow_condition": n_cond,
            "tomorrow_temps": n_temps,
            "tomorrow_rain": n_rain,
        }


def _current_temp(config: WeatherSettings, inputs: Inputs, live_weather: Any) -> str:
    if config.temperature_entity:
        sensor = inputs.state(config.temperature_entity)
        if sensor is not None and sensor.state not in _NO_STATE:
            formatted = _format_number(sensor.state, 1)
            if formatted != PLACEHOLDER:
                return formatted
    if live_weather is not None:
        return _format_number(live_weather.attributes.get("temperature"), 1)
    return PLACEHOLDER


def _day_slots(
    forecast: Forecast | None,
    target_day: date,
    rain_threshold: int,
    now: datetime,
    *,
    fallback_condition: str | None = None,
) -> tuple[str, str, str]:
    entries = _entries_for_day(forecast, target_day, now) if forecast else []
    kind = forecast.kind if forecast else "daily"

    condition = _pick_condition(entries, kind) or fallback_condition
    cond_text = WEATHER_CONDITIONS.get(condition, condition) if condition else PLACEHOLDER

    day_max, night_min = _pick_temps(entries, kind)
    if day_max is not None and night_min is not None:
        temps_text = f"{_format_number(day_max, 0)}/{_format_number(night_min, 0)}"
    elif day_max is not None:
        temps_text = _format_number(day_max, 0)
    elif night_min is not None:
        temps_text = f"{PLACEHOLDER}/{_format_number(night_min, 0)}"
    else:
        temps_text = PLACEHOLDER

    rain_text = _format_rain(entries, rain_threshold)
    return cond_text, temps_text, rain_text


def _entries_for_day(
    forecast: Forecast, target_day: date, now: datetime
) -> list[tuple[Mapping[str, Any], datetime]]:
    matched: list[tuple[Mapping[str, Any], datetime]] = []
    for entry in forecast.entries:
        try:
            start = datetime.fromisoformat(str(entry.get("datetime")))
        except ValueError:
            continue
        local_start = start.astimezone(now.tzinfo) if start.tzinfo else start.replace(tzinfo=now.tzinfo)
        if local_start.date() == target_day:
            matched.append((entry, local_start))
    return matched


def _pick_condition(entries: Sequence[tuple[Mapping[str, Any], datetime]], kind: str) -> str | None:
    if not entries:
        return None
    if kind == "twice_daily":
        for entry, _ in entries:
            if entry.get("is_daytime") is not False and isinstance(entry.get("condition"), str):
                return entry["condition"]
    if kind == "hourly":
        midday = min(entries, key=lambda pair: abs(pair[1].hour - 12))
        if isinstance(midday[0].get("condition"), str):
            return midday[0]["condition"]
    for entry, _ in entries:
        if isinstance(entry.get("condition"), str):
            return entry["condition"]
    return None


def _pick_temps(
    entries: Sequence[tuple[Mapping[str, Any], datetime]], kind: str
) -> tuple[float | None, float | None]:
    if not entries:
        return None, None
    raw = [entry for entry, _ in entries]
    if kind == "twice_daily":
        day_temps = _nums([e for e in raw if e.get("is_daytime") is True], "temperature")
        night_temps = _nums([e for e in raw if e.get("is_daytime") is False], "temperature")
        if day_temps or night_temps:
            day_max = max(day_temps) if day_temps else None
            night_min = min(night_temps) if night_temps else min(_nums(raw, "templow"), default=None)
            return day_max, night_min
    all_temps = _nums(raw, "temperature")
    lows = _nums(raw, "templow")
    day_max = max(all_temps, default=None)
    if lows:
        night_min = min(lows)
    elif kind == "hourly" and len(all_temps) > 1:
        night_min = min(all_temps)
    else:
        night_min = None
    return day_max, night_min


def _format_rain(entries: Sequence[tuple[Mapping[str, Any], datetime]], threshold: int) -> str:
    if not entries:
        return PLACEHOLDER
    raw = [entry for entry, _ in entries]
    probs = _nums(raw, "precipitation_probability")
    if probs:
        max_prob = max(probs)
        label = "Yes" if max_prob >= threshold else "No"
        return f"{label} {_format_number(max_prob, 0)}%"
    amounts = _nums(raw, "precipitation")
    if amounts:
        total = sum(amounts)
        if total > 0:
            rounded = _format_number(total, 1)
            if rounded.endswith(".0"):
                rounded = rounded[:-2]
            return f"Yes {rounded}"
        return "No"
    return PLACEHOLDER


def _nums(entries: Sequence[Mapping[str, Any]], key: str) -> list[float]:
    return [
        float(v)
        for e in entries
        if isinstance(v := e.get(key), int | float) and not isinstance(v, bool)
    ]


def _format_number(value: Any, places: int) -> str:
    if value is None or isinstance(value, bool):
        return PLACEHOLDER
    try:
        number = Decimal(str(value))
        if not number.is_finite():
            return PLACEHOLDER
        return str(number.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP))
    except ArithmeticError:
        return PLACEHOLDER


WEATHER = Weather()
