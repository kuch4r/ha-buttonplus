"""Desired MQTT output and the diff against what was last sent. No Home Assistant imports.

Desired output is the full topic -> payload map of everything HA shows on the device;
only topics whose payload differs from the last send are published. Resync = forget
what was sent.
"""

from __future__ import annotations

from collections.abc import Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass


@dataclass(frozen=True)
class Publish:
    topic: str
    payload: str
    retain: bool = True  # the device gets its state back after a reboot, as with the blueprints


def diff(
    desired: Mapping[str, str], sent: Mapping[str, str], volatile: AbstractSet[str] = frozenset()
) -> list[Publish]:
    """Publishes for topics that are new or changed, in topic order; `volatile` ones not retained."""
    return [
        Publish(topic, payload, topic not in volatile)
        for topic, payload in sorted(desired.items())
        if sent.get(topic) != payload
    ]
