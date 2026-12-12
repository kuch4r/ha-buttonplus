"""Persistent storage for Button+."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .core.notifications import Notice
from .core.settings import DeviceSettings, default_settings

_LOGGER = logging.getLogger(__name__)
BACKUP_VERSION = 1
SETTINGS_VERSION = 1
SETTINGS_MINOR_VERSION = 1
NOTICES_VERSION = 1


class BackupError(Exception):
    """The backup could not be written."""


class BackupStore:
    """The device config as it was before the integration first wrote to it.

    Keyed by macid, so re-onboarding the same device keeps the original. Contains
    broker and Wi-Fi credentials: never log its content.
    """

    def __init__(self, hass: HomeAssistant, macid: str) -> None:
        self._hass = hass
        self._macid = macid
        self._store: Store[dict[str, Any]] = Store(
            hass, BACKUP_VERSION, f"{DOMAIN}.backup.{macid}", private=True
        )

    async def async_load(self) -> dict[str, Any] | None:
        return await self._store.async_load()

    async def async_save_original(self, config: dict[str, Any]) -> bool:
        """Store `config` unless a backup exists. Returns whether it was stored; raises BackupError."""
        if await self._store.async_load() is not None:
            _LOGGER.debug("Keeping existing backup for %s", self._macid)
            return False
        await self._store.async_save(config)
        # Store logs write errors instead of raising them, so read the file back.
        if await Store(self._hass, BACKUP_VERSION, self._store.key, private=True).async_load() is None:
            raise BackupError(f"Could not write the backup of {self._macid}")
        _LOGGER.debug("Backed up original config of %s", self._macid)
        return True

    async def async_remove(self) -> None:
        await self._store.async_remove()


class _SettingsFile(Store[dict[str, Any]]):
    async def _async_migrate_func(
        self, old_major_version: int, old_minor_version: int, old_data: dict[str, Any]
    ) -> dict[str, Any]:
        """Bring older settings files up to date; every format change adds a step here."""
        if old_major_version > SETTINGS_VERSION:
            raise NotImplementedError
        data = dict(old_data)
        if old_minor_version < 1:
            data.setdefault("applied", None)
            data.setdefault("applied_generation", None)
        return data


class SettingsStore:
    """The settings being edited (draft) and the generation last pushed to the device (applied).

    Every saved draft gets the next generation number, so the applier can promote
    exactly what it pushed even if the user saved a newer draft meanwhile.
    """

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store = _SettingsFile(
            hass, SETTINGS_VERSION, f"{DOMAIN}.settings.{entry_id}", minor_version=SETTINGS_MINOR_VERSION
        )
        self.draft: DeviceSettings = default_settings()
        self.draft_generation = 0
        self.applied: DeviceSettings | None = None
        self.applied_generation: int | None = None
        self._listeners: list[Callable[[], None]] = []

    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Called whenever a new draft is saved."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    async def async_load(self) -> None:
        data = await self._store.async_load()
        if data is None:
            return
        self.draft = DeviceSettings.from_dict(data["draft"])
        self.draft_generation = data["draft_generation"]
        self.applied = None if data["applied"] is None else DeviceSettings.from_dict(data["applied"])
        self.applied_generation = data["applied_generation"]

    async def async_save_draft(self, settings: DeviceSettings) -> int:
        """Store a new draft and return its generation."""
        self.draft = settings
        self.draft_generation += 1
        generation = self.draft_generation  # another save may run while this one writes
        for listener in list(self._listeners):
            listener()
        await self._async_write()
        return generation

    async def async_mark_applied(self, generation: int, settings: DeviceSettings) -> None:
        """Record that `settings`, saved as draft `generation`, are now on the device.

        A newer draft may exist by then; the device still runs what was pushed. Refuses a
        generation that was never saved or is older than the one already applied.
        """
        if generation > self.draft_generation:
            raise ValueError(f"Generation {generation} was never saved (draft is {self.draft_generation})")
        if self.applied_generation is not None and generation < self.applied_generation:
            raise ValueError(f"Generation {generation} is older than applied {self.applied_generation}")
        self.applied = settings
        self.applied_generation = generation
        await self._async_write()

    async def async_remove(self) -> None:
        await self._store.async_remove()

    async def _async_write(self) -> None:
        await self._store.async_save(
            {
                "draft": self.draft.to_dict(),
                "draft_generation": self.draft_generation,
                "applied": None if self.applied is None else self.applied.to_dict(),
                "applied_generation": self.applied_generation,
            }
        )


class NoticeStore:
    """The "press" notification rules' states, so an acknowledgement survives a restart."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, Any]] = Store(hass, NOTICES_VERSION, f"{DOMAIN}.notices.{entry_id}")

    async def async_load(self) -> dict[str, Notice]:
        data = await self._store.async_load() or {}
        return {rule_id: Notice.from_dict(notice) for rule_id, notice in data.items()}

    def save(self, notices: dict[str, Notice]) -> None:
        """Written shortly after, so a burst of state changes is one write."""
        data = {rule_id: notice.to_dict() for rule_id, notice in notices.items()}
        self._store.async_delay_save(lambda: data, 1)

    async def async_remove(self) -> None:
        await self._store.async_remove()
