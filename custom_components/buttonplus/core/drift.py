"""Compare a compiled config with what the device reports, on owned fields only. No HA imports.

Firmware may add defaults (new fields, new sections) and the user may change unowned settings;
neither is drift. Paths name the differing field, e.g. `displayitems/0/fontsize`.
"""

from __future__ import annotations

from typing import Any

from .broker import OWNED_BROKER_ID
from .compiler import compile_config
from .layout import Layout
from .settings import DeviceSettings

_ITEM_IDS = {"buttons": "buttonid", "displayitems": "displayitemid"}


def owned_drift(expected: dict[str, Any], actual: dict[str, Any]) -> list[str]:
    """Paths where `actual` (a GET /config response) differs from the compiled `expected`."""
    drift: list[str] = []
    for section, id_key in _ITEM_IDS.items():
        if not isinstance(actual.get(section), list):
            drift.append(section)
            continue
        drift += _items(section, id_key, expected.get(section) or [], actual[section])
    drift += _brokers(expected.get("brokers") or [], actual.get("brokers"))
    return drift


def config_drift(
    settings: DeviceSettings, layout: Layout, device_config: dict[str, Any], broker: dict[str, Any]
) -> list[str]:
    """Owned fields where the device no longer has `settings`, compiled onto its own config."""
    return owned_drift(compile_config(settings, layout, device_config, broker), device_config)


def _by_id(items: list[Any], id_key: str) -> dict[str, Any]:
    return {str(item.get(id_key)): item for item in items if isinstance(item, dict)}


def _items(section: str, id_key: str, expected: list[Any], actual: list[Any]) -> list[str]:
    want, have = _by_id(expected, id_key), _by_id(actual, id_key)
    drift = [f"{section}/{item_id}" for item_id in have if item_id not in want]
    for item_id, item in want.items():
        path = f"{section}/{item_id}"
        drift += _differs(path, item, have[item_id]) if item_id in have else [path]
    return sorted(drift)


def _brokers(expected: list[Any], actual: Any) -> list[str]:
    have = _by_id(actual if isinstance(actual, list) else [], "brokerid")
    drift = []
    for broker_id, broker in _by_id(expected, "brokerid").items():
        path = f"brokers/{broker_id}"
        if broker_id not in have:
            drift += [path] if broker_id == OWNED_BROKER_ID else []
        elif broker_id == OWNED_BROKER_ID:
            drift += _differs(path, broker, have[broker_id])
        elif have[broker_id].get("hassdiscovery") is not False:
            drift.append(f"{path}/hassdiscovery")
    return drift


def _differs(path: str, expected: Any, actual: Any) -> list[str]:
    """Fields of `expected` that `actual` lacks or holds differently; extra fields in `actual` are fine."""
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return [path]
        return [
            p for key, value in expected.items() for p in _differs(f"{path}/{key}", value, actual.get(key))
        ]
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            return [path]
        return [
            p
            for i, (e, a) in enumerate(zip(expected, actual, strict=True))
            for p in _differs(f"{path}/{i}", e, a)
        ]
    return [] if expected == actual else [path]
