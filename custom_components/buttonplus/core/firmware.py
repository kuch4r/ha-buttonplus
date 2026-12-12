"""Firmware updates: the newest matching release from backend.button.plus versus the device.

Detection only. A release suits a device when its `PSRAM` flag matches the device's
(`info.psram`; V2 hardware builds carry `-V2` and `PSRAM: true`), and it is stable unless the
user opted into unstable builds. Versions compare by their dotted numeric part, so newest is by
date: `1.081` (81) came before `1.11` (11).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

URL = "https://backend.button.plus/firmware/list"
HEADERS = {"Content-Type": "application/json"}  # the server answers 415 without it

_VERSION = re.compile(r"(\d+(?:\.\d+)*)(?:-.*)?")


@dataclass(frozen=True)
class Release:
    version: str
    date: datetime
    stable: bool
    psram: bool
    notes: str


def parse_releases(data: Any) -> list[Release]:
    """Device firmware releases; malformed entries and other firmware types are skipped."""
    if not isinstance(data, list):
        return []
    releases = []
    for entry in data:
        if not isinstance(entry, dict) or entry.get("FirmwareType", 0) != 0:
            continue
        version, date, stable, psram = (entry.get(k) for k in ("Version", "Date", "Stable", "PSRAM"))
        if not (isinstance(version, str) and isinstance(date, str)):
            continue
        if not (isinstance(stable, bool) and isinstance(psram, bool)):
            continue
        try:
            when = datetime.fromisoformat(date)
        except ValueError:
            continue
        notes = entry.get("Description")
        releases.append(Release(version, when, stable, psram, notes if isinstance(notes, str) else ""))
    return releases


def version_key(version: str) -> tuple[int, ...] | None:
    """`3.1.9-V2` -> (3, 1, 9); None when there is no leading dotted number."""
    match = _VERSION.fullmatch(version)
    return tuple(int(part) for part in match.group(1).split(".")) if match else None


def latest(releases: Iterable[Release], *, psram: bool, unstable: bool = False) -> Release | None:
    candidates = [r for r in releases if r.psram == psram and (r.stable or unstable)]
    return max(candidates, key=lambda r: r.date, default=None)


def latest_version(
    installed: str, releases: Iterable[Release], *, psram: bool, unstable: bool = False
) -> str:
    """The version to offer: `installed` unless the newest candidate is higher."""
    newest = latest(releases, psram=psram, unstable=unstable)
    have = version_key(installed)
    offer = version_key(newest.version) if newest else None
    if have is None or offer is None or _padded(offer, have) <= _padded(have, offer):
        return installed
    return newest.version


def _padded(key: tuple[int, ...], other: tuple[int, ...]) -> tuple[int, ...]:
    """Pad with zeros so `3.1` and `3.1.0` compare equal."""
    return key + (0,) * (len(other) - len(key))
