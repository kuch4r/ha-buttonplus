"""Desired MQTT output and the diff against what was last sent. No Home Assistant imports.

Desired output is the full topic -> payload map of everything HA shows on the device;
only topics whose payload differs from the last send are published. Topics sent before
but no longer desired are cleared with an empty retained payload. Resync = keep the sent
topics but mark their state unknown (`None`), so all are published or cleared again.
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


CLEAR = ""  # an empty retained payload deletes the retained message on the broker


def diff(
    desired: Mapping[str, str], sent: Mapping[str, str | None], volatile: AbstractSet[str] = frozenset()
) -> list[Publish]:
    """Publishes for topics that are new, changed or no longer desired, in topic order.

    `volatile` topics are sent non-retained, after first clearing whatever value the broker may
    still retain for them (unknown after start or resync)."""
    changed = [
        (t, CLEAR if t in volatile and sent.get(t) is None else p)
        for t, p in desired.items()
        if t not in sent or sent[t] != p
    ]
    stale = [(t, CLEAR) for t, p in sent.items() if t not in desired and p != CLEAR]
    return [Publish(t, p, t not in volatile or p == CLEAR) for t, p in sorted(changed + stale)]
