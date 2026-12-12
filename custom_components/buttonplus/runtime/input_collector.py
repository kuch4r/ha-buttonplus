"""Resolve Requirements into Inputs: follow exactly the required states, templates and
persistent notifications, and debounce their changes into renders."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.exceptions import TemplateError
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.event import (
    TrackStates,
    TrackTemplate,
    TrackTemplateResult,
    async_track_state_change_filtered,
    async_track_template_result,
)
from homeassistant.helpers.template import Template

from ..core.inputs import EntityState, Inputs, Notification
from ..core.requirements import Requirements

_LOGGER = logging.getLogger(__name__)
COOLDOWN = 1.0  # seconds; the first change renders at once, a burst renders once more after it


class InputCollector:
    """`on_change` runs in the event loop."""

    def __init__(self, hass: HomeAssistant, on_change: Callable[[], None]) -> None:
        self._hass = hass
        self._requirements = Requirements()
        self._untracks: list[Callable[[], None]] = []
        self._templates: dict[str, str] = {}
        self._template_errors: dict[str, str] = {}
        self._notifications: dict[str, Notification] = {}
        self._refreshing = False
        self._debouncer = Debouncer(
            hass, _LOGGER, cooldown=COOLDOWN, immediate=True, function=callback(lambda: on_change())
        )

    @callback
    def track(self, requirements: Requirements) -> None:
        """Follow these inputs from now on, instead of the previous ones."""
        self._requirements = requirements
        self._untrack()
        if requirements.entities or requirements.domains:
            self._untracks.append(
                async_track_state_change_filtered(
                    self._hass,
                    TrackStates(False, set(requirements.entities), set(requirements.domains)),
                    self._changed,
                ).async_remove
            )
        if requirements.templates:
            info = async_track_template_result(
                self._hass,
                [TrackTemplate(_TextTemplate(source, self._hass), None) for source in requirements.templates],
                self._templates_changed,
                log_fn=lambda level, message: _LOGGER.debug(message),  # errors become problems
            )
            self._untracks.append(info.async_remove)
            self._refreshing = True  # the first results, without a render
            try:
                info.async_refresh()
            finally:
                self._refreshing = False
        if requirements.notifications:
            self._notifications = {
                key: _notification(n) for key, n in _current_notifications(self._hass).items()
            }
            self._untracks.append(
                persistent_notification.async_register_callback(self._hass, self._notifications_changed)
            )

    @property
    def inputs(self) -> Inputs:
        wanted = self._requirements
        states = [s for e in wanted.entities if (s := self._hass.states.get(e)) is not None]
        states += self._hass.states.async_all(list(wanted.domains)) if wanted.domains else []
        return Inputs(
            states={s.entity_id: EntityState(s.state, dict(s.attributes)) for s in states},
            templates=dict(self._templates),
            template_errors=dict(self._template_errors),
            notifications=dict(self._notifications),
        )

    @callback
    def stop(self) -> None:
        self._untrack()
        self._debouncer.async_shutdown()

    @callback
    def _untrack(self) -> None:
        while self._untracks:
            self._untracks.pop()()
        self._templates.clear()
        self._template_errors.clear()
        self._notifications.clear()

    @callback
    def _changed(self, _event: Event[EventStateChangedData] | None = None) -> None:
        self._hass.async_create_task(self._debouncer.async_call(), eager_start=True)

    @callback
    def _templates_changed(self, event: Event[Any] | None, updates: list[TrackTemplateResult]) -> None:
        for update in updates:
            source = update.template.template
            if isinstance(update.result, TemplateError):
                self._templates.pop(source, None)
                self._template_errors[source] = str(update.result)
            else:
                self._templates[source] = str(update.result)
                self._template_errors.pop(source, None)
        if not self._refreshing:  # time-driven refreshes, e.g. `now()`, come without an event
            self._changed()

    @callback
    def _notifications_changed(
        self, update: persistent_notification.UpdateType, notifications: dict[str, Any]
    ) -> None:
        for key, notification in notifications.items():
            if update is persistent_notification.UpdateType.REMOVED:
                self._notifications.pop(key, None)
            else:
                self._notifications[key] = _notification(notification)
        self._changed()


class _TextTemplate(Template):
    """Rendered as text: HA would parse `21.00` into the number 21.0."""

    @callback
    def async_render(self, variables: Any = None, parse_result: bool = True, **kwargs: Any) -> Any:
        return super().async_render(variables, False, **kwargs)


def _notification(data: Any) -> Notification:
    return Notification(data["notification_id"], data.get("title"), data["message"])


def _current_notifications(hass: HomeAssistant) -> dict[str, Any]:
    """HA has no public getter; its websocket subscription reads the same store."""
    return dict(persistent_notification._async_get_or_create_notifications(hass))  # noqa: SLF001
