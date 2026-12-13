"""Shared test helpers."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from custom_components.buttonplus.core.textfit import aligned

FIXTURES = Path(__file__).parent / "fixtures"


def load_device_config(name: str) -> dict[str, Any]:
    """Return a fresh copy of a captured `GET /config` response."""
    return json.loads((FIXTURES / "device" / f"{name}.json").read_text(encoding="utf-8"))


def load_capture(scenario: str, firmware: str = "3.1.9-V2") -> list[dict[str, Any]]:
    """MQTT messages the probe recorded on the real device: `t` (s), `topic`, `payload`, `retain`."""
    path = FIXTURES / "device" / "captures" / firmware / f"{scenario}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


class Clock:
    """Virtual time: `sleep` advances it instantly so throttling is measured, not waited for."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds
        await asyncio.sleep(0)


def without_leds(desired: dict[str, str]) -> dict[str, str]:
    """Rendered output without the LED topics, which every render has for the compiled buttons."""
    return {topic: payload for topic, payload in desired.items() if "/led/" not in topic}


def centred_clock(text: str, width: int = 100) -> str:
    """The default clock's value: centred with leading spaces."""
    return aligned(text, "", "", width=width, fontsize=5, align="center")
