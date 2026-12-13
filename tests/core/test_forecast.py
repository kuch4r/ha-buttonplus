"""Weather forecast summary: max temperature, rain and wind over the next 12 hours."""

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.buttonplus.core.forecast import next_change, summary, window
from custom_components.buttonplus.core.inputs import Forecast

NOW = datetime(2026, 12, 13, 9, 40, tzinfo=UTC)


def _hour(offset: int, **values) -> dict:
    start = NOW.replace(minute=0) + timedelta(hours=offset)
    return {"datetime": start.isoformat(), **values}


def _hourly(hours: range, **values) -> Forecast:
    return Forecast("hourly", tuple(_hour(h, **values) for h in hours))


def test_hourly_window_is_the_current_hour_and_the_next_12() -> None:
    forecast = _hourly(range(-2, 24))
    assert [e["datetime"] for e in window(forecast, NOW)] == [_hour(h)["datetime"] for h in range(13)]


def test_max_temperature_highest_rain_chance_and_wind_in_the_window() -> None:
    entries = [
        _hour(h, temperature=5 + h, precipitation_probability=8 * h, wind_speed=20 - h) for h in range(-3, 20)
    ]
    forecast = Forecast("hourly", tuple(entries))
    assert summary(forecast, NOW) == "17° 96% ↑20"


def test_rain_is_the_total_amount_rounded_up_then_the_highest_chance() -> None:
    forecast = _hourly(
        range(13), temperature=7.4, precipitation=0.2, precipitation_probability=70, wind_speed=12.5
    )
    assert summary(forecast, NOW) == "7° ↓3 70% ↑13"


def test_without_a_probability_rain_is_the_amount_alone() -> None:
    assert summary(_hourly(range(13), precipitation=0.25), NOW) == "↓4"
    assert summary(_hourly(range(13), precipitation=0), NOW) == "↓0"
    assert summary(_hourly(range(1), precipitation=0.02), NOW) == "↓1"
    assert summary(_hourly(range(3), precipitation=0.1), NOW) == "↓1"  # 0.30000000000000004


def test_missing_values_are_left_out() -> None:
    assert summary(_hourly(range(13), temperature=-0.5), NOW) == "-1°"
    assert summary(_hourly(range(13), wind_speed=3), NOW) == "↑3"


@pytest.mark.parametrize(
    "forecast",
    [None, Forecast("hourly", ()), _hourly(range(-30, -20), temperature=5), _hourly(range(13))],
)
def test_nothing_to_show_is_the_placeholder(forecast) -> None:
    assert summary(forecast, NOW) == "--"


def test_twice_daily_uses_the_periods_overlapping_the_next_12_hours() -> None:
    periods = [
        {"datetime": "2026-12-12T18:00:00+00:00", "temperature": 1, "is_daytime": False},
        {"datetime": "2026-12-13T06:00:00+00:00", "temperature": 8, "is_daytime": True},
        {"datetime": "2026-12-13T18:00:00+00:00", "temperature": 3, "is_daytime": False},
        {"datetime": "2026-12-14T06:00:00+00:00", "temperature": 12, "is_daytime": True},
    ]
    forecast = Forecast("twice_daily", tuple(periods))
    assert [e["temperature"] for e in window(forecast, NOW)] == [8, 3]


def test_daily_uses_today_and_tomorrow_once_the_window_reaches_it() -> None:
    days = [{"datetime": f"2026-12-{d}T00:00:00+00:00", "temperature": d} for d in (12, 13, 14)]
    forecast = Forecast("daily", tuple(days))
    assert [e["temperature"] for e in window(forecast, NOW)] == [13]
    assert [e["temperature"] for e in window(forecast, NOW.replace(hour=14))] == [13, 14]


def test_entries_without_a_readable_time_are_skipped() -> None:
    forecast = Forecast("hourly", ({"datetime": "soon", "temperature": 30}, _hour(0, temperature=5)))
    assert summary(forecast, NOW) == "5°"


def test_next_change_is_when_an_entry_enters_or_leaves_the_window() -> None:
    forecast = _hourly(range(-1, 24))
    assert next_change(forecast, NOW) == NOW.replace(minute=0) + timedelta(hours=1)
    assert next_change(Forecast("hourly", (_hour(0),)), NOW) == NOW.replace(minute=0) + timedelta(hours=1)
    assert next_change(None, NOW) is None
    assert next_change(Forecast("hourly", (_hour(-5),)), NOW) is None
