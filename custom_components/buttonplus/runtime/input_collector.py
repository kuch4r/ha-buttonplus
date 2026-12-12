"""Resolve Requirements into Inputs: follow exactly the required states, debounce changes."""

from __future__ import annotations

import logging
from collections.abc import Callable

from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.event import TrackStates, async_track_state_change_filtered

from ..core.inputs import EntityState, Inputs
from ..core.requirements import Requirements

_LOGGER = logging.getLogger(__name__)
COOLDOWN = 1.0  # seconds; the first change renders at once, a burst renders once more after it


class InputCollector:
    """`on_change` runs in the event loop."""

    def __init__(self, hass: HomeAssistant, on_change: Callable[[], None]) -> None:
        self._hass = hass
        self._requirements = Requirements()
        self._tracker: Callable[[], None] | None = None
        self._debouncer = Debouncer(
            hass, _LOGGER, cooldown=COOLDOWN, immediate=True, function=callback(lambda: on_change())
        )

    @callback
    def track(self, requirements: Requirements) -> None:
        """Follow these states from now on, instead of the previous ones."""
        self._requirements = requirements
        self._untrack()
        if requirements:
            self._tracker = async_track_state_change_filtered(
                self._hass,
                TrackStates(False, set(requirements.entities), set(requirements.domains)),
                self._changed,
            ).async_remove

    @property
    def inputs(self) -> Inputs:
        wanted = self._requirements
        states = [s for e in wanted.entities if (s := self._hass.states.get(e)) is not None]
        states += self._hass.states.async_all(list(wanted.domains)) if wanted.domains else []
        return Inputs(states={s.entity_id: EntityState(s.state, dict(s.attributes)) for s in states})

    @callback
    def stop(self) -> None:
        self._untrack()
        self._debouncer.async_shutdown()

    @callback
    def _untrack(self) -> None:
        if self._tracker:
            self._tracker()
            self._tracker = None

    @callback
    def _changed(self, _event: Event[EventStateChangedData]) -> None:
        self._hass.async_create_task(self._debouncer.async_call(), eager_start=True)
