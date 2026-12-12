"""Shared test helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).parent / "fixtures"


def load_device_config(name: str) -> dict[str, Any]:
    """Return a fresh copy of a captured `GET /config` response."""
    return json.loads((FIXTURES / "device" / f"{name}.json").read_text(encoding="utf-8"))
