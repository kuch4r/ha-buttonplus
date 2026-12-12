"""Admin-only download of the device config as it was before onboarding."""

from __future__ import annotations

from http import HTTPStatus

from aiohttp import web
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.exceptions import Unauthorized

from .const import CONF_MACID, DOMAIN
from .store import BackupStore


class BackupView(HomeAssistantView):
    """GET /api/buttonplus/backup/<entry_id>: the original config as a JSON file (contains credentials)."""

    url = "/api/buttonplus/backup/{entry_id}"
    name = "api:buttonplus:backup"
    requires_auth = True

    async def get(self, request: web.Request, entry_id: str) -> web.Response:
        if not request[KEY_HASS_USER].is_admin:
            raise Unauthorized
        hass = request.app[KEY_HASS]
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN:
            return self.json_message("Unknown entry", HTTPStatus.NOT_FOUND)
        macid = entry.data[CONF_MACID]
        backup = await BackupStore(hass, macid).async_load()
        if backup is None:
            return self.json_message("No backup", HTTPStatus.NOT_FOUND)
        return self.json(
            backup,
            headers={"Content-Disposition": f'attachment; filename="buttonplus-{macid}-backup.json"'},
        )
