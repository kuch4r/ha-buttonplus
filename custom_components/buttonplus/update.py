"""Firmware: the newest suitable release versus the device. Detection only, no install."""

from __future__ import annotations

from homeassistant.components.update import UpdateEntity, UpdateEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ButtonPlusConfigEntry
from .core.firmware import Release, latest, latest_version
from .entity import ButtonPlusEntity
from .firmware import FirmwareList, firmware_list

SUMMARY_LIMIT = 255  # HA's limit for release_summary


async def async_setup_entry(
    hass: HomeAssistant, entry: ButtonPlusConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([FirmwareUpdate(entry, firmware_list(hass))])


class FirmwareUpdate(ButtonPlusEntity, UpdateEntity):
    _attr_translation_key = "firmware"
    _attr_supported_features = UpdateEntityFeature.RELEASE_NOTES

    def __init__(self, entry: ButtonPlusConfigEntry, releases: FirmwareList) -> None:
        super().__init__(entry, entry.runtime_data, "firmware")
        self._list = releases

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._list.async_add_listener(self.async_write_ha_state))
        self.async_on_remove(
            self._runtime.async_add_config_listener(lambda _config: self.async_write_ha_state())
        )

    async def async_update(self) -> None:
        """`homeassistant.update_entity` checks the release list on demand."""
        await self._list.async_request_refresh()

    @property
    def available(self) -> bool:
        """Not tied to the device being online, and a failed fetch keeps the last list."""
        return True

    @property
    def installed_version(self) -> str | None:
        return self._runtime.firmware or None

    @property
    def latest_version(self) -> str | None:
        if self._list.data is None or not self._runtime.firmware:
            return None
        return latest_version(self._runtime.firmware, self._list.data, psram=self._runtime.psram)

    @property
    def release_summary(self) -> str | None:
        release = self._offered()
        return release.notes[:SUMMARY_LIMIT] if release and release.notes else None

    async def async_release_notes(self) -> str | None:
        release = self._offered()
        return release.notes if release else None

    def _offered(self) -> Release | None:
        if self._list.data is None or self.latest_version == self.installed_version:
            return None
        return latest(self._list.data, psram=self._runtime.psram)
