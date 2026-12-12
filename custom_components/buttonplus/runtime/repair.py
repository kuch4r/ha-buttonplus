"""Drift repair: a fixable issue while the device no longer holds the applied settings.

Checked on every /config read. Not while an apply runs (the device is mid-change), and
not while detached: after "Restore backup" the device is meant to differ.
"""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir

from ..const import CONF_BROKER, DOMAIN
from ..core.apply_state import Machine, State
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
