"""Weather forecast summary for the next 12 hours: max temperature, rain, wind. No HA imports.

Entries are HA's converted forecast (the entity's units). An entry covers its period, which
depends on the forecast kind; every entry overlapping [now, now + 12 h) counts.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from .inputs import Forecast

HORIZON = timedelta(hours=12)
PERIOD = {"hourly": timedelta(hours=1), "twice_daily": timedelta(hours=12), "daily": timedelta(days=1)}
PLACEHOLDER = "--"


def window(forecast: Forecast, now: datetime) -> list[Mapping[str, Any]]:
    period = PERIOD.get(forecast.kind, PERIOD["daily"])
    return [entry for entry, start in _timed(forecast, now) if start < now + HORIZON and start + period > now]


def summary(forecast: Forecast | None, units: Mapping[str, Any], now: datetime) -> str:
    """E.g. "12C 70% 15km/h" (the device has no degree sign); a value no entry has is left out.
    Rain is the highest probability, or the total amount when the provider gives no probability."""
    entries = window(forecast, now) if forecast else []
    parts: list[str] = []
    if (high := _max(entries, "temperature")) is not None:
        unit = str(units.get("temperature_unit") or "").replace("°", "")
        parts.append(f"{_round(high, 0)}{unit}")
    if (chance := _max(entries, "precipitation_probability")) is not None:
        parts.append(f"{_round(chance, 0)}%")
    elif amounts := _values(entries, "precipitation"):
        parts.append(f"{_round(sum(amounts), 1)}{units.get('precipitation_unit') or ''}")
    if (wind := _max(entries, "wind_speed")) is not None:
        parts.append(f"{_round(wind, 0)}{units.get('wind_speed_unit') or ''}")
    return " ".join(parts) or PLACEHOLDER


def next_change(forecast: Forecast | None, now: datetime) -> datetime | None:
    """When an entry next enters or leaves the window; None when none will."""
    if forecast is None:
        return None
    period = PERIOD.get(forecast.kind, PERIOD["daily"])
    moments = [m for _, start in _timed(forecast, now) for m in (start - HORIZON, start + period) if m > now]
    return min(moments, default=None)


def _timed(forecast: Forecast, now: datetime) -> list[tuple[Mapping[str, Any], datetime]]:
    timed = []
    for entry in forecast.entries:
        try:
            start = datetime.fromisoformat(str(entry.get("datetime")))
        except ValueError:
            continue
        timed.append((entry, start if start.tzinfo else start.replace(tzinfo=now.tzinfo)))
    return timed


def _values(entries: Sequence[Mapping[str, Any]], key: str) -> list[float]:
    return [float(v) for e in entries if isinstance(v := e.get(key), int | float) and not isinstance(v, bool)]


def _max(entries: Sequence[Mapping[str, Any]], key: str) -> float | None:
    return max(_values(entries, key), default=None)


def _round(value: float, places: int) -> str:
    return str(Decimal(str(value)).quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP))
