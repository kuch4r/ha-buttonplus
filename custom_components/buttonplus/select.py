"""The page the device shows; selecting one sends `page/set`."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ButtonPlusConfigEntry
from .const import DOMAIN
from .core.navigation import HOME_PAGE
from .entity import ButtonPlusEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ButtonPlusConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([PageSelect(entry)])


def option(page: int) -> str:
    return "home" if page == HOME_PAGE else f"page_{page}"


class PageSelect(ButtonPlusEntity, SelectEntity):
    _attr_translation_key = "page"

    def __init__(self, entry: ButtonPlusConfigEntry) -> None:
        super().__init__(entry, entry.runtime_data, "page")
        self._display = entry.runtime_data.display

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._display.pages.add_listener(self.async_write_ha_state))
        self.async_on_remove(self._display.state.add_listener(lambda _old, _new: self.async_write_ha_state()))

    @property
    def options(self) -> list[str]:
        return [option(page) for page in self._display.page_order]

    @property
    def current_option(self) -> str | None:
        page = self._display.pages.page
        return option(page) if page in self._display.page_order else None

    async def async_select_option(self, option_: str) -> None:
        if not self._display.state.machine.publishing:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="not_publishing")
        self._display.set_page(self._display.page_order[self.options.index(option_)])
