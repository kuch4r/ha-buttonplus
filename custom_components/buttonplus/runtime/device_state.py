"""The one apply_state machine of a device, shared by the applier and the sync."""

from __future__ import annotations

from collections.abc import Callable

from ..core.apply_state import Event, Machine, transition

Listener = Callable[[Machine, Machine], None]


class DeviceState:
    """Holds the machine and tells listeners `(old, new)` whenever it changes."""

    def __init__(self, machine: Machine | None = None) -> None:
        self._machine = machine or Machine()
        self._listeners: list[Listener] = []

    @property
    def machine(self) -> Machine:
        return self._machine

    @machine.setter
    def machine(self, new: Machine) -> None:
        old, self._machine = self._machine, new
        if new != old:
            for listener in list(self._listeners):
                listener(old, new)

    def fire(self, event: Event) -> Machine:
        self.machine = transition(self._machine, event)
        return self._machine

    def add_listener(self, listener: Listener) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)
