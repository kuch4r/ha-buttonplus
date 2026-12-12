"""Repair issues.

Drift: a fixable issue while the device no longer holds the applied settings. Checked on
every /config read. Not while an apply runs (the device is mid-change), and not while
detached: after "Restore backup" the device is meant to differ.

Missing entities: an issue while the applied settings name entities HA no longer has,
because they were removed or renamed. Fixed by changing the settings in the panel.
"""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.start import async_at_started

from ..const import CONF_BROKER, DOMAIN
from ..core.apply_state import Machine, State
from ..core.compiler import referenced_entities
from ..core.drift import config_drift
from ..core.layout import LayoutError, parse_layout
from ..store import SettingsStore
from .device_state import DeviceState

CHECKED = (State.OFFLINE, State.SYNCING, State.LIVE)


def issue_id(entry: ConfigEntry) -> str:
    return f"drift_{entry.entry_id}"


class DriftWatcher:
    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, store: SettingsStore, state: DeviceState
    ) -> None:
        self._hass = hass
        self._entry = entry
        self._store = store
        self._state = state
        self.unsub = state.add_listener(self._state_changed)

    @callback
    def check(self, config: dict[str, Any]) -> None:
        applied = self._store.applied
        if self._state.machine.state not in CHECKED or applied is None:
            return
        try:
            layout = parse_layout(config["info"])
        except LayoutError:
            return
        drift = config_drift(applied, layout, config, self._entry.data[CONF_BROKER])
        if not drift:
            self.clear()
            return
        ir.async_create_issue(
            self._hass,
            DOMAIN,
            issue_id(self._entry),
            is_fixable=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key="drift",
            translation_placeholders={"name": self._entry.title, "fields": ", ".join(drift[:5])},
            data={"entry_id": self._entry.entry_id},
        )

    @callback
    def clear(self) -> None:
        ir.async_delete_issue(self._hass, DOMAIN, issue_id(self._entry))

    @callback
    def _state_changed(self, _old: Machine, new: Machine) -> None:
        if new.state is State.DETACHED:
            self.clear()


def missing_issue_id(entry: ConfigEntry) -> str:
    return f"missing_entities_{entry.entry_id}"


class MissingEntityWatcher:
    """Checked once HA has started, and again on registry changes, on an entity's state
    appearing or going, and on every apply. An entity counts while it is in the entity
    registry (even disabled) or has a state (e.g. YAML entities without a unique ID).
    The issue goes when the device unloads, e.g. is disabled."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, store: SettingsStore, state: DeviceState
    ) -> None:
        self._hass = hass
        self._entry = entry
        self._store = store
        self._started = False
        self._followed: frozenset[str] = frozenset()
        self._untrack: CALLBACK_TYPE | None = None
        self._unsubs: list[CALLBACK_TYPE] = [state.add_listener(lambda _old, _new: self.check())]
        self._unsubs.append(async_at_started(hass, self._ha_started))  # may run at once

    @callback
    def stop(self) -> None:
        if self._untrack:
            self._untrack()
            self._untrack = None
        while self._unsubs:
            self._unsubs.pop()()
        ir.async_delete_issue(self._hass, DOMAIN, missing_issue_id(self._entry))  # nothing keeps it current

    @callback
    def check(self) -> None:
        if not self._started:
            return
        applied = self._store.applied
        names = referenced_entities(applied) if applied else frozenset()
        self._follow(names)
        registry = er.async_get(self._hass)
        states = self._hass.states
        missing = sorted(n for n in names if registry.async_get(n) is None and states.get(n) is None)
        if not missing:
            ir.async_delete_issue(self._hass, DOMAIN, missing_issue_id(self._entry))
            return
        ir.async_create_issue(
            self._hass,
            DOMAIN,
            missing_issue_id(self._entry),
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="missing_entities",
            translation_placeholders={"name": self._entry.title, "entities": ", ".join(missing)},
        )

    @callback
    def _ha_started(self, _hass: HomeAssistant) -> None:
        self._started = True
        bus = self._hass.bus
        self._unsubs.append(bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, self._registry_changed))
        self.check()

    @callback
    def _registry_changed(self, _event: Event[er.EventEntityRegistryUpdatedData]) -> None:
        self.check()

    @callback
    def _follow(self, names: frozenset[str]) -> None:
        if names == self._followed:
            return
        if self._untrack:
            self._untrack()
            self._untrack = None
        self._followed = names
        if names:
            self._untrack = async_track_state_change_event(self._hass, list(names), self._state_changed)

    @callback
    def _state_changed(self, event: Event[EventStateChangedData]) -> None:
        if event.data["old_state"] is None or event.data["new_state"] is None:
            self.check()
