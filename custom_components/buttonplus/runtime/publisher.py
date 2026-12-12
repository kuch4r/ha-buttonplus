"""Rate-limited MQTT publisher. Sends only changes, and nothing while paused.

The runtime pauses it outside the `syncing` and `live` states, so nothing is sent while
an apply is running. Messages are spaced 1/rate seconds apart; while a burst is going,
a newer payload for a topic replaces the queued one.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from collections.abc import Set as AbstractSet

from ..core.output import CLEAR, diff

_LOGGER = logging.getLogger(__name__)

DEFAULT_RATE = 10.0  # msg/s; conservative, the device's burst limit is not measured yet

Send = Callable[[str, str, bool], Awaitable[None]]


class Publisher:
    def __init__(
        self,
        send: Send,
        *,
        rate: float = DEFAULT_RATE,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._send = send
        self._interval = 1 / rate
        self._sleep = sleep
        self._desired: dict[str, str] = {}
        self._volatile: frozenset[str] = frozenset()
        self._sent: dict[str, str | None] = {}
        self._paused = True
        self._task: asyncio.Task[None] | None = None
        self._idle = asyncio.Event()
        self._idle.set()

    @property
    def paused(self) -> bool:
        return self._paused

    def update(self, desired: Mapping[str, str], volatile: AbstractSet[str] = frozenset()) -> None:
        """`volatile` topics are sent non-retained."""
        self._desired = dict(desired)
        self._volatile = frozenset(volatile)
        self._kick()

    def pause(self) -> None:
        self._paused = True

    def stop(self) -> None:
        """Pause and drop a send loop in progress, e.g. on unload."""
        self.pause()
        if self._task:
            self._task.cancel()

    def resume(self) -> None:
        self._paused = False
        self._kick()

    def resync(self) -> None:
        """Publish the whole desired output again, and clear every topic sent before that is no
        longer desired."""
        self._sent = dict.fromkeys(self._sent)  # a send in flight records into the old map
        self._kick()

    async def async_wait_idle(self) -> None:
        await self._idle.wait()

    def _kick(self) -> None:
        if self._paused or (self._task and not self._task.done()):
            return
        if not diff(self._desired, self._sent, self._volatile):
            return
        self._idle.clear()
        self._task = asyncio.get_running_loop().create_task(self._run())

    async def _run(self) -> None:
        try:
            while not self._paused and (pending := diff(self._desired, self._sent, self._volatile)):
                publish, sent = pending[0], self._sent
                try:
                    await self._send(publish.topic, publish.payload, publish.retain)
                except Exception:  # any send error: keep `sent` accurate, retry on the next change
                    _LOGGER.warning("Publishing to %s failed; will retry on the next change", publish.topic)
                    return
                if publish.payload == CLEAR and publish.topic not in self._desired:
                    sent.pop(publish.topic, None)
                else:
                    sent[publish.topic] = publish.payload
                await self._sleep(self._interval)
        finally:
            self._idle.set()
