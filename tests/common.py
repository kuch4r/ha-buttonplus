"""Shared test helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).parent / "fixtures"


def load_device_config(name: str) -> dict[str, Any]:
    """Return a fresh copy of a captured `GET /config` response."""
    return json.loads((FIXTURES / "device" / f"{name}.json").read_text(encoding="utf-8"))


def load_capture(scenario: str, firmware: str = "3.1.9-V2") -> list[dict[str, Any]]:
    """MQTT messages the probe recorded on the real device: `t` (s), `topic`, `payload`, `retain`."""
    path = FIXTURES / "device" / "captures" / firmware / f"{scenario}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
