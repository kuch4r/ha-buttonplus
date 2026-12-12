"""Persistent storage for Button+."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
BACKUP_VERSION = 1


class BackupStore:
    """The device config as it was before the integration first wrote to it.

    Keyed by macid, so re-onboarding the same device keeps the original. Contains
    broker and Wi-Fi credentials: never log its content.
    """

    def __init__(self, hass: HomeAssistant, macid: str) -> None:
        self._macid = macid
        self._store: Store[dict[str, Any]] = Store(
            hass, BACKUP_VERSION, f"{DOMAIN}.backup.{macid}", private=True
        )

    async def async_load(self) -> dict[str, Any] | None:
        return await self._store.async_load()

    async def async_save_original(self, config: dict[str, Any]) -> bool:
        """Store `config` unless a backup already exists. Returns whether it was stored."""
        if await self._store.async_load() is not None:
            _LOGGER.debug("Keeping existing backup for %s", self._macid)
            return False
        await self._store.async_save(config)
        _LOGGER.debug("Backed up original config of %s", self._macid)
        return True

    async def async_remove(self) -> None:
        await self._store.async_remove()
