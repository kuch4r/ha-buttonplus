"""Keeps the publisher in step with the device.

The firmware has no availability topic (probe), so a device that comes back is noticed by
its first message after a silence; it sends sensors every 10 s. Coming back, a broker
reconnect or a verified apply means `syncing`: forget what was sent, publish everything
(throttled), then `live`. The publisher runs only while the machine allows publishing.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Callable

from ..core.apply_state import Event, Machine, State
from .device_state import DeviceState
from .publisher import Publisher

SILENCE = 30.0  # three missed 10 s sensor rounds


class DeviceSync:
    def __init__(
        self,
        state: DeviceState,
        publisher: Publisher,
        *,
        silence: float = SILENCE,
        clock: Callable[[], float] = time.monotonic,
        on_resync: Callable[[], None] = lambda: None,
    ) -> None:
        """`on_resync` runs whenever a full publish starts, i.e. the device may have lost state."""
        self._state = state
        self._publisher = publisher
        self._silence = silence
        self._clock = clock
        self._on_resync = on_resync
        self._last_seen: float | None = None
        self._task: asyncio.Task[None] | None = None
        state.add_listener(self._on_change)

    def device_message(self) -> None:
        """Any message from the device's topics arrived."""
        now = self._clock()
        back = self._last_seen is None or now - self._last_seen > self._silence
        self._last_seen = now
        if not back:
            return
        if self._state.machine.state is State.OFFLINE:
            self._state.fire(Event.DEVICE_SEEN)
        else:
            self._reboot()

    def device_lost(self) -> None:
        self._last_seen = None
        self._state.fire(Event.DEVICE_LOST)

    def broker_reconnected(self) -> None:
        self._reboot()

    def stop(self) -> None:
        """Stop syncing and publishing, e.g. on unload."""
        if self._task:
            self._task.cancel()
        self._publisher.stop()

    async def async_wait_idle(self) -> None:
        while self._task and not self._task.done():
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    def _reboot(self) -> None:
        before = self._state.machine
        if self._state.fire(Event.REBOOT) == before and before.state is State.SYNCING:
            self._start_sync()  # already syncing: the device lost what was sent so far

    def _on_change(self, _old: Machine, new: Machine) -> None:
        if new.publishing:
            self._publisher.resume()
        else:
            self._publisher.pause()
        if new.state is State.SYNCING:
            self._start_sync()

    def _start_sync(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
        self._publisher.resync()
        self._on_resync()
        self._task = asyncio.get_running_loop().create_task(self._finish_sync())

    async def _finish_sync(self) -> None:
        await self._publisher.async_wait_idle()
        if self._state.machine.state is State.SYNCING:
            self._state.fire(Event.SYNCED)
