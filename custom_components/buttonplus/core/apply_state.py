"""Per-device runtime state machine (ARCHITECTURE section 4). Pure transitions, no HA imports.

offline -> syncing -> live -> applying -> verifying -> syncing -> live
                        \\-> detached (after "Restore backup": no publishing, no repairs)
Apply needs only HTTP, so it also starts from offline (MQTT silent, e.g. broken broker settings).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class State(StrEnum):
    OFFLINE = "offline"
    SYNCING = "syncing"  # throttled full publish
    LIVE = "live"  # diffs only
    APPLYING = "applying"  # POST /configsave in flight
    VERIFYING = "verifying"  # reading /config back until owned fields match
    DETACHED = "detached"


class Event(StrEnum):
    DEVICE_SEEN = "device_seen"
    DEVICE_LOST = "device_lost"
    SYNCED = "synced"  # full publish done
    REBOOT = "reboot"  # device reboot or broker reconnect
    APPLY = "apply"
    PUSHED = "pushed"  # configsave accepted
    VERIFIED = "verified"
    FAILED = "failed"  # push or verification failed
    DETACH = "detach"
    ATTACH = "attach"


@dataclass(frozen=True)
class Machine:
    state: State = State.OFFLINE
    queued: bool = False  # an apply requested while one was running

    @property
    def publishing(self) -> bool:
        return self.state in (State.SYNCING, State.LIVE)


_CONNECTED = (State.SYNCING, State.LIVE)
_APPLY = (State.APPLYING, State.VERIFYING)

_TABLE: dict[tuple[State, Event], State] = {
    (State.OFFLINE, Event.DEVICE_SEEN): State.SYNCING,
    (State.SYNCING, Event.SYNCED): State.LIVE,
    **{(s, Event.REBOOT): State.SYNCING for s in _CONNECTED},
    **{(s, Event.DEVICE_LOST): State.OFFLINE for s in _CONNECTED},
    **{(s, Event.APPLY): State.APPLYING for s in (State.OFFLINE, *_CONNECTED, State.DETACHED)},
    (State.APPLYING, Event.PUSHED): State.VERIFYING,
    (State.VERIFYING, Event.VERIFIED): State.SYNCING,
    **{(s, Event.FAILED): State.SYNCING for s in _APPLY},
    (State.DETACHED, Event.ATTACH): State.SYNCING,
}


def transition(machine: Machine, event: Event) -> Machine:
    """The machine after `event`; events that do not apply in the current state change nothing.

    The device may reboot while applying, so a lost device does not interrupt an apply; the
    verification timeout reports FAILED instead.
    """
    if event is Event.DETACH:
        return Machine(State.DETACHED)
    if machine.state in _APPLY:
        if event is Event.APPLY:
            return Machine(machine.state, queued=True)
        if (
            machine.queued
            and (machine.state, event) in _TABLE
            and _TABLE[machine.state, event] is State.SYNCING
        ):
            return Machine(State.APPLYING)
    target = _TABLE.get((machine.state, event))
    return machine if target is None else Machine(target, machine.queued)
