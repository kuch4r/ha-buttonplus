"""Auto brightness: one level (0-100, as on `brightness/set`) for the whole device.
No Home Assistant imports.

Sources: a light sensor (the device's own by default, or an HA illuminance sensor) on a log
scale between a dark and a bright level, the sun's elevation, or fixed day/night times.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any

from .errors import SettingsError

MODES = ("lux", "sun", "time")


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
        }


def lux_level(lux: float, b: Brightness) -> int:
    if lux <= b.dark_lux:
        return b.minimum
    span = math.log(b.bright_lux) - math.log(b.dark_lux)
    return _between((math.log(lux) - math.log(b.dark_lux)) / span, b)


def sun_level(elevation: float, b: Brightness) -> int:
    return _between((elevation - b.low_elevation) / (b.high_elevation - b.low_elevation), b)


def time_level(now: datetime, b: Brightness) -> tuple[int, datetime]:
    """Level now and when it next changes; `now` is local, times are wall-clock times."""
    changes = sorted(
        (datetime.combine(now.date() + timedelta(days=day), at, now.tzinfo), level)
        for day in (-1, 0, 1)
        for at, level in ((b.day_start, b.maximum), (b.night_start, b.minimum))
    )
    current = next(level for at, level in reversed(changes) if at <= now)
    following = next(at for at, _ in changes if at > now)
    return current, following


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


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise SettingsError(f"Expected a non-empty string or null, got {value!r}")
    return value


def _time(value: Any) -> time:
    try:
        return time.fromisoformat(value)
    except ValueError as err:
        raise SettingsError(f"Expected a time HH:MM, got {value!r}") from err
