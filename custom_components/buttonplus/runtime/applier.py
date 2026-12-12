"""Apply the settings draft to the device: push, verify by reading /config back, then promote.

Drives the apply_state machine. Waiting for the device on MQTT and swapping the slot map
join in later steps; until then a verified read-back ends the apply.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from ..core.apply_state import Event, Machine, transition
from ..core.compiler import compile_config
from ..core.drift import owned_drift
from ..core.layout import LayoutError, parse_layout
from ..device_client import DeviceClient, DeviceError
from ..store import SettingsStore
from .device_state import DeviceState

_LOGGER = logging.getLogger(__name__)

VERIFY_TIMEOUT = 60.0  # configsave may reboot the device; how long it takes is not measured yet
POLL_INTERVAL = 2.0


class ApplyError(Exception):
    """The draft is not on the device; the applied settings are unchanged."""


class Applier:
    """One per device. Applies run one at a time; a draft saved meanwhile is applied next."""

    def __init__(
        self,
        client: DeviceClient,
        store: SettingsStore,
        broker: dict[str, Any],
        *,
        state: DeviceState,
        macid: str | None = None,
        verify_timeout: float = VERIFY_TIMEOUT,
        poll_interval: float = POLL_INTERVAL,
    ) -> None:
        self._client = client
        self._store = store
        self._broker = broker
        self._macid = macid
        self._state = state
        self._verify_timeout = verify_timeout
        self._poll_interval = poll_interval
        self._lock = asyncio.Lock()

    @property
    def machine(self) -> Machine:
        return self._state.machine

    @machine.setter
    def machine(self, machine: Machine) -> None:
        self._state.machine = machine

    async def async_apply(self) -> None:
        """Apply the current draft; raises ApplyError if it did not reach the device."""
        accepted = transition(self.machine, Event.APPLY)
        if accepted == self.machine:
            raise ApplyError(f"Cannot apply while {self.machine.state}")
        self.machine = accepted
        async with self._lock:
            settings, generation = self._store.draft, self._store.draft_generation
            try:
                device_config = await self._client.get_config()
                if self._macid is not None and device_config["info"].get("macid") != self._macid:
                    raise DeviceError(f"Another device answers at this address, not {self._macid}")
                layout = parse_layout(device_config["info"])
                compiled = compile_config(settings, layout, device_config, self._broker)
                await self._client.save_config(compiled)
                self.machine = transition(self.machine, Event.PUSHED)
                await self._verify(compiled)
            except (DeviceError, LayoutError, TimeoutError) as err:
                self.machine = transition(self.machine, Event.FAILED)
                raise ApplyError(f"Apply failed: {err}") from err
            await self._store.async_mark_applied(generation, settings)
            self.machine = transition(self.machine, Event.VERIFIED)

    async def _verify(self, compiled: dict[str, Any]) -> None:
        async with asyncio.timeout(self._verify_timeout):
            while True:
                try:
                    drift = owned_drift(compiled, await self._client.get_config())
                except DeviceError:
                    drift = ["unreachable"]
                if not drift:
                    return
                _LOGGER.debug("Waiting for the device to report the pushed config: %s", drift[:5])
                await asyncio.sleep(self._poll_interval)
