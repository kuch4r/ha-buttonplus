"""Auto brightness: one level for the whole device, from lux, sun elevation or fixed times."""

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.buttonplus.core.brightness import (
    Brightness,
    Inputs,
    Level,
    level,
    light_sensor,
    lux_level,
    manual_until,
    screen_off,
    settle,
    sun_level,
    time_level,
)
from custom_components.buttonplus.core.settings import SettingsError
from tests.common import load_device_config

B = Brightness(minimum=10, maximum=100, dark_lux=5, bright_lux=500)
TZ = ZoneInfo("Europe/Dublin")


@pytest.mark.parametrize(("lux", "level"), [(0, 10), (5, 10), (50, 55), (500, 100), (5000, 100)])
def test_lux_maps_on_a_log_scale(lux: float, level: int) -> None:
    """50 lux is half way between 5 and 500 on a log scale."""
    assert lux_level(lux, B) == level


@pytest.mark.parametrize(("elevation", "level"), [(-20, 10), (-6, 10), (2, 55), (10, 100), (60, 100)])
def test_sun_elevation_maps_linearly(elevation: float, level: int) -> None:
    assert sun_level(elevation, B) == level


def test_time_mode_is_bright_by_day_until_night_starts() -> None:
    b = Brightness(minimum=10, maximum=100, day_start=time(7), night_start=time(22))
    now = datetime(2026, 12, 12, 12, 0, tzinfo=TZ)
    assert time_level(now, b) == (100, datetime(2026, 12, 12, 22, 0, tzinfo=TZ))


def test_time_mode_is_dim_at_night_until_the_next_morning() -> None:
    b = Brightness(minimum=10, maximum=100, day_start=time(7), night_start=time(22))
    now = datetime(2026, 12, 12, 23, 0, tzinfo=TZ)
    assert time_level(now, b) == (10, datetime(2026, 12, 13, 7, 0, tzinfo=TZ))
    early = datetime(2026, 12, 13, 6, 59, tzinfo=TZ)
    assert time_level(early, b) == (10, datetime(2026, 12, 13, 7, 0, tzinfo=TZ))


def test_time_mode_with_night_before_day_wraps_midnight() -> None:
    """Night from 01:00 to 09:00."""
    b = Brightness(minimum=10, maximum=100, day_start=time(9), night_start=time(1))
    assert time_level(datetime(2026, 12, 12, 0, 30, tzinfo=TZ), b)[0] == 100
    assert time_level(datetime(2026, 12, 12, 5, 0, tzinfo=TZ), b)[0] == 10


def test_small_changes_are_held_back_by_hysteresis() -> None:
    assert settle(None, 55, B) == 55
    assert settle(55, 58, B) == 55
    assert settle(55, 60, B) == 60
    assert settle(55, 50, B) == 50


def test_limits_are_always_reached_despite_hysteresis() -> None:
    """A lamp switched off must reach the minimum, even if it is only 2 points away."""
    assert settle(12, 10, B) == 10
    assert settle(98, 100, B) == 100


def test_round_trip_through_dict() -> None:
    b = Brightness(mode="time", day_start=time(6, 30), sensor="sensor.lux", night_off=True)
    assert Brightness.from_dict(b.to_dict()) == b


@pytest.mark.parametrize(
    "data",
    [
        {"mode": "disco"},
        {"minimum": 80, "maximum": 20},
        {"maximum": 101},
        {"dark_lux": 500, "bright_lux": 5},
        {"dark_lux": 0},
        {"low_elevation": 10, "high_elevation": -6},
        {"day_start": "25:00"},
        {"sensor": ""},
        {"night_off": "yes"},
    ],
)
def test_malformed_brightness_is_refused(data: dict) -> None:
    with pytest.raises(SettingsError):
        Brightness.from_dict(data)


DAY = datetime(2026, 12, 12, 12, 0, tzinfo=TZ)
NIGHT = datetime(2026, 12, 12, 23, 0, tzinfo=TZ)
NIGHT_OFF = Brightness(minimum=10, maximum=100, night_off=True)


def test_light_sensor_is_found_by_type() -> None:
    config = load_device_config("reference_3.1.9-V2")
    assert light_sensor(config) == "sens2"
    assert light_sensor({"sensors": []}) is None


def test_level_is_unknown_until_the_sensor_reports() -> None:
    assert level(B, Inputs(), DAY) == Level(None, None)


def test_lux_mode_settles_on_the_current_level() -> None:
    assert level(B, Inputs(lux=50), DAY).value == 55
    assert level(B, Inputs(lux=55), DAY, current=55).value == 55


def test_sun_mode_uses_the_elevation() -> None:
    sun = Brightness(mode="sun", minimum=10, maximum=100)
    assert level(sun, Inputs(elevation=2), DAY).value == 55


def test_time_mode_wakes_up_at_the_next_change() -> None:
    timed = Brightness(mode="time", minimum=10, maximum=100)
    assert level(timed, Inputs(), DAY) == Level(100, datetime(2026, 12, 12, 22, 0, tzinfo=TZ))


def test_night_off_switches_the_screen_off_at_night() -> None:
    assert level(NIGHT_OFF, Inputs(lux=50), NIGHT) == Level(0, datetime(2026, 12, 13, 7, 0, tzinfo=TZ))
    assert screen_off(NIGHT_OFF, NIGHT)


def test_night_off_keeps_the_screen_on_by_day() -> None:
    assert level(NIGHT_OFF, Inputs(lux=50), DAY) == Level(55, datetime(2026, 12, 12, 22, 0, tzinfo=TZ))
    assert not screen_off(NIGHT_OFF, DAY)


def test_a_woken_screen_stays_on_until_the_wake_ends() -> None:
    awake = NIGHT + timedelta(seconds=30)
    assert level(NIGHT_OFF, Inputs(lux=50), NIGHT, awake_until=awake) == Level(55, awake)
    assert not screen_off(NIGHT_OFF, NIGHT, awake_until=awake)
    assert screen_off(NIGHT_OFF, awake, awake_until=awake)


def test_night_off_works_with_equal_limits() -> None:
    fixed = Brightness(minimum=80, maximum=80, night_off=True)
    assert not screen_off(fixed, DAY)
    assert screen_off(fixed, NIGHT)


def test_a_wake_lights_the_screen_before_any_reading() -> None:
    woken = level(NIGHT_OFF, Inputs(), NIGHT, awake_until=NIGHT + timedelta(seconds=30))
    assert woken.value == NIGHT_OFF.maximum


def test_next_change_is_never_in_the_past_when_clocks_go_back() -> None:
    """Dublin, 25 Oct 2026: 01:00-02:00 happens twice; night began at the first 01:30."""
    dublin = ZoneInfo("Europe/Dublin")
    b = Brightness(night_off=True, day_start=time(7), night_start=time(1, 30))
    now = datetime(2026, 10, 25, 1, 15, fold=1, tzinfo=dublin)  # second pass, 01:15 GMT
    result = level(b, Inputs(lux=50), now)
    assert result.value == 0
    assert result.next_wakeup > now


@pytest.mark.parametrize(("hour", "minute", "dark"), [(2, 5, True), (3, 0, False)])
def test_a_skipped_night_start_begins_at_the_clock_change(hour: int, minute: int, dark: bool) -> None:
    """Dublin, 29 Mar 2026: 01:00 GMT jumps to 02:00 IST, so a 01:30 night start never shows."""
    b = Brightness(night_off=True, day_start=time(2, 15), night_start=time(1, 30))
    now = datetime(2026, 3, 29, hour, minute, tzinfo=ZoneInfo("Europe/Dublin"))
    assert screen_off(b, now) is dark


def test_a_manual_level_holds_for_five_minutes() -> None:
    until = manual_until(DAY)
    assert until == DAY + timedelta(minutes=5)
    assert level(B, Inputs(lux=50), DAY, manual=30, manual_until=until) == Level(30, until)
    assert level(B, Inputs(lux=50), until, manual=30, manual_until=until).value == 55


@pytest.mark.parametrize("fold", [0, 1])
def test_a_manual_hold_is_five_real_minutes_when_the_clocks_go_back(fold: int) -> None:
    """Dublin, 25 Oct 2026: 01:58 happens twice, first in IST and then in GMT."""
    now = datetime(2026, 10, 25, 1, 58, fold=fold, tzinfo=ZoneInfo("Europe/Dublin"))
    until = manual_until(now)
    assert until.astimezone(UTC) - now.astimezone(UTC) == timedelta(minutes=5)


def test_a_manual_hold_is_five_real_minutes_when_the_clocks_go_forward() -> None:
    """Dublin, 29 Mar 2026: 00:58 GMT plus five minutes is 02:03 IST."""
    now = datetime(2026, 3, 29, 0, 58, tzinfo=ZoneInfo("Europe/Dublin"))
    later = datetime(2026, 3, 29, 2, 2, tzinfo=ZoneInfo("Europe/Dublin"))
    assert level(B, Inputs(lux=50), later, manual=30, manual_until=manual_until(now)).value == 30


def test_a_manual_level_overrides_night_off() -> None:
    until = manual_until(NIGHT)
    assert level(NIGHT_OFF, Inputs(lux=50), NIGHT, manual=40, manual_until=until) == Level(40, until)
    assert not screen_off(NIGHT_OFF, NIGHT, manual_until=until)


def test_times_are_kept_to_the_minute() -> None:
    assert Brightness.from_dict({"day_start": "07:00:30"}).day_start == time(7)
    with pytest.raises(SettingsError):
        Brightness.from_dict({"day_start": "07:00:30", "night_start": "07:00:10"})
