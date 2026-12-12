"""Auto brightness: one level (0-100, as on `brightness/set`) for the whole device.
No Home Assistant imports.

With `night_off` the screen is off (level 0) between night and day start; a press wakes
it for a while.

Sources: a light sensor (the device's own by default, or an HA illuminance sensor) on a log
scale between a dark and a bright level, the sun's elevation, or fixed day/night times.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from typing import Any

from .errors import SettingsError

MODES = ("lux", "sun", "time")
MANUAL_HOLD = timedelta(minutes=5)
LIGHT_SENSOR_TYPE = 7  # `sensors[].type` of the ambient light sensor (reference config)


@dataclass(frozen=True)
class Brightness:
    mode: str = "lux"
    minimum: int = 10
    maximum: int = 100
    sensor: str | None = None  # HA illuminance sensor; None = the device's own light sensor
    dark_lux: float = 5.0
    bright_lux: float = 500.0
    low_elevation: float = -6.0
    high_elevation: float = 10.0
    day_start: time = time(7)
    night_start: time = time(22)
    hysteresis: int = 5
    night_off: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Brightness:
        d = cls()
        try:
            b = cls(
                mode=_choice(data.get("mode", d.mode), MODES),
                minimum=_int(data.get("minimum", d.minimum), 0, 100),
                maximum=_int(data.get("maximum", d.maximum), 0, 100),
                sensor=_optional_str(data.get("sensor")),
                dark_lux=_positive(data.get("dark_lux", d.dark_lux)),
                bright_lux=_positive(data.get("bright_lux", d.bright_lux)),
                low_elevation=_number(data.get("low_elevation", d.low_elevation)),
                high_elevation=_number(data.get("high_elevation", d.high_elevation)),
                day_start=_time(data.get("day_start", d.day_start.isoformat("minutes"))),
                night_start=_time(data.get("night_start", d.night_start.isoformat("minutes"))),
                hysteresis=_int(data.get("hysteresis", d.hysteresis), 0, 50),
                night_off=_bool(data.get("night_off", d.night_off)),
            )
        except (TypeError, AttributeError) as err:
            raise SettingsError(f"Malformed brightness: {err!r}") from err
        if b.minimum > b.maximum:
            raise SettingsError("Brightness minimum is above the maximum")
        if b.dark_lux >= b.bright_lux:
            raise SettingsError("Dark lux level must be below the bright one")
        if b.low_elevation >= b.high_elevation:
            raise SettingsError("Low sun elevation must be below the high one")
        if b.day_start == b.night_start:
            raise SettingsError("Day and night cannot start at the same time")
        return b

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "minimum": self.minimum,
            "maximum": self.maximum,
            "sensor": self.sensor,
            "dark_lux": self.dark_lux,
            "bright_lux": self.bright_lux,
            "low_elevation": self.low_elevation,
            "high_elevation": self.high_elevation,
            "day_start": self.day_start.isoformat("minutes"),
            "night_start": self.night_start.isoformat("minutes"),
            "hysteresis": self.hysteresis,
            "night_off": self.night_off,
        }


@dataclass(frozen=True)
class Inputs:
    lux: float | None = None
    elevation: float | None = None


@dataclass(frozen=True)
class Level:
    value: int | None  # None: not known yet, send nothing
    next_wakeup: datetime | None  # when it changes by time alone


def light_sensor(device_config: dict[str, Any]) -> str | None:
    """The `sensorid` of the device's own light sensor, if it has one."""
    for sensor in device_config.get("sensors", []):
        if sensor.get("type") == LIGHT_SENSOR_TYPE:
            return sensor.get("sensorid")
    return None


def level(
    b: Brightness,
    inputs: Inputs,
    now: datetime,
    *,
    current: int | None = None,
    awake_until: datetime | None = None,
    manual: int | None = None,
    manual_until: datetime | None = None,
) -> Level:
    """`current` is the last level sent with the screen on; `now` is local."""
    if manual is not None and manual_until is not None and now < manual_until:
        return Level(manual, manual_until)
    wakeups: list[datetime] = []
    if b.mode == "time":
        target, change = time_level(now, b)
        wakeups.append(change)
    elif b.mode == "sun":
        target = None if inputs.elevation is None else sun_level(inputs.elevation, b)
    else:
        target = None if inputs.lux is None else lux_level(inputs.lux, b)
    value = current if target is None else settle(current, target, b)
    if b.night_off:
        wakeups.append(_daytime(now, b)[1])
        if awake_until is not None and now < awake_until:
            wakeups.append(awake_until)
        if screen_off(b, now, awake_until=awake_until):
            value = 0
        elif not value and not _daytime(now, b)[0]:
            value = b.maximum  # woken at night with no level known yet
    return Level(value, min(wakeups, default=None))


def screen_off(
    b: Brightness, now: datetime, *, awake_until: datetime | None = None, manual_until: datetime | None = None
) -> bool:
    held = any(until is not None and now < until for until in (awake_until, manual_until))
    return b.night_off and not held and not _daytime(now, b)[0]


def manual_until(now: datetime) -> datetime:
    """A level set by hand holds for a while, then automatic brightness takes over again."""
    return now.astimezone(UTC) + MANUAL_HOLD  # UTC: real minutes, also across clock changes


def lux_level(lux: float, b: Brightness) -> int:
    if lux <= b.dark_lux:
        return b.minimum
    span = math.log(b.bright_lux) - math.log(b.dark_lux)
    return _between((math.log(lux) - math.log(b.dark_lux)) / span, b)


def sun_level(elevation: float, b: Brightness) -> int:
    return _between((elevation - b.low_elevation) / (b.high_elevation - b.low_elevation), b)


def time_level(now: datetime, b: Brightness) -> tuple[int, datetime]:
    """Level now and when it next changes; `now` is local, times are wall-clock times."""
    day, change = _daytime(now, b)
    return (b.maximum if day else b.minimum), change


def _daytime(now: datetime, b: Brightness) -> tuple[bool, datetime]:
    """Whether it is day, and when that next changes.

    Compared in UTC: aware times sharing a zone compare by wall time, which repeats when
    clocks go back.
    """
    changes = sorted(
        (_instant(datetime.combine(now.date() + timedelta(days=offset), at, now.tzinfo)), day)
        for offset in (-1, 0, 1)
        for at, day in ((b.day_start, True), (b.night_start, False))
    )
    utc = now.astimezone(UTC)
    day = next(day for at, day in reversed(changes) if at <= utc)
    return day, next(at for at, _ in changes if at > utc).astimezone(now.tzinfo)


def _instant(local: datetime) -> datetime:
    """The UTC instant of a wall time: the first one if it repeats, the clock change if skipped."""
    first, second = (local.replace(fold=fold).astimezone(UTC) for fold in (0, 1))
    if first <= second:
        return first
    naive = local.replace(tzinfo=None)
    while first - second > timedelta(seconds=1):  # the change lies between the two readings
        middle = second + (first - second) / 2
        if middle.astimezone(local.tzinfo).replace(tzinfo=None) < naive:
            second = middle
        else:
            first = middle
    return first.replace(microsecond=0)


def settle(current: int | None, target: int, b: Brightness) -> int:
    """Hold back changes smaller than the hysteresis, except reaching a limit."""
    if current is None or target in (b.minimum, b.maximum):
        return target
    return target if abs(target - current) >= b.hysteresis else current


def _between(fraction: float, b: Brightness) -> int:
    fraction = min(max(fraction, 0.0), 1.0)
    return round(b.minimum + fraction * (b.maximum - b.minimum))


def _choice(value: Any, choices: tuple[str, ...]) -> str:
    if value not in choices:
        raise SettingsError(f"Expected one of {choices}, got {value!r}")
    return value


def _int(value: Any, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise SettingsError(f"Expected an integer in {low}..{high}, got {value!r}")
    return value


def _number(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise SettingsError(f"Expected a number, got {value!r}")
    return float(value)


def _positive(value: Any) -> float:
    number = _number(value)
    if number <= 0:
        raise SettingsError(f"Expected a positive number, got {value!r}")
    return number


def _bool(value: Any) -> bool:
    if not isinstance(value, bool):
        raise SettingsError(f"Expected true or false, got {value!r}")
    return value


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise SettingsError(f"Expected a non-empty string or null, got {value!r}")
    return value


def _time(value: Any) -> time:
    try:
        return time.fromisoformat(value).replace(second=0, microsecond=0)  # stored as HH:MM
    except ValueError as err:
        raise SettingsError(f"Expected a time HH:MM, got {value!r}") from err
