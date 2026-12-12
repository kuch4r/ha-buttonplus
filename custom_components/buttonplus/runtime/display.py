"""HA glue for what the device shows: render the applied settings, publish over MQTT, resync.

Nothing is rendered before settings were applied, because until then the device has none
of our display items.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from homeassistant.components import mqtt
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_track_point_in_time
from homeassistant.util import dt as dt_util

from ..const import CONF_DEVICE_ID
from ..core.apply_state import Machine, State
from ..core.navigation import HOME_PAGE, nav_buttons, page_after, pages
from ..core.render import render
from ..core.topics import Press, Topics, parse_press
from ..store import SettingsStore
from . import DeviceRuntime
from .device_state import DeviceState
from .page_tracker import PageTracker
from .publisher import Publisher
from .sync import DeviceSync


class DisplayOutput:
    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, runtime: DeviceRuntime, store: SettingsStore
    ) -> None:
        self._hass = hass
        self._runtime = runtime
        self._store = store
        self.topics = Topics(entry.data[CONF_DEVICE_ID])
        self.state = DeviceState()
        self.publisher = Publisher(self._async_send)
        self.sync = DeviceSync(self.state, self.publisher, on_resync=self._reassert_page)
        self._unsubs: list[Callable[[], None]] = []
        self._timer: CALLBACK_TYPE | None = None
        self.pages = PageTracker()

    async def async_start(self) -> None:
        for topic in self.topics.subscriptions:
            self._unsubs.append(await mqtt.async_subscribe(self._hass, topic, self._message))
        self._unsubs.append(self._runtime.async_add_listener(self._online_changed))
        self._unsubs.append(mqtt.async_subscribe_connection_status(self._hass, self._broker_changed))
        self._unsubs.append(self.state.add_listener(self._state_changed))
        self.render()

    @callback
    def async_stop(self) -> None:
        self.sync.stop()
        if self._timer:
            self._timer()
            self._timer = None
        while self._unsubs:
            self._unsubs.pop()()

    @callback
    def render(self, _now: datetime | None = None) -> None:
        if self._timer:
            self._timer()
            self._timer = None
        if self._store.applied is None:
            return
        result = render(self._store.applied, self._runtime.layout, self.topics, dt_util.now())
        self.publisher.update(result.desired, result.volatile)
        if result.next_wakeup:
            self._timer = async_track_point_in_time(self._hass, self.render, result.next_wakeup)

    async def _async_send(self, topic: str, payload: str, retain: bool) -> None:
        await mqtt.async_publish(self._hass, topic, payload, qos=0, retain=retain)

    @callback
    def _message(self, msg: mqtt.ReceiveMessage) -> None:
        self.sync.device_message()
        if msg.topic == self.topics.page_state:
            self.pages.state(str(msg.payload))
        button = self.topics.button_of(msg.topic)
        if button is None or (press := parse_press(str(msg.payload))) is None:
            return
        self.pages.press(button)
        if press is Press.CLICK:
            self._navigate(button)

    @callback
    def _navigate(self, button: str) -> None:
        """Nav press: HA switches the page, the firmware does not (probe)."""
        nav = nav_buttons(self._runtime.layout).get(button)
        if nav is None or self._store.applied is None or not self.state.machine.publishing:
            return
        self._set_page(page_after(self.pages.page, nav, pages(self._store.applied)))

    @callback
    def _set_page(self, page: int) -> None:
        self.pages.page = page
        self._hass.async_create_task(
            mqtt.async_publish(self._hass, self.topics.page_set, str(page), qos=0, retain=False)
        )

    @callback
    def _broker_changed(self, connected: bool) -> None:
        if connected:
            self.sync.broker_reconnected()

    @callback
    def _online_changed(self) -> None:
        if not self._runtime.online:
            self.sync.device_lost()

    @callback
    def _state_changed(self, old: Machine, new: Machine) -> None:
        if old.state is State.VERIFYING and new.state is State.SYNCING:
            self.render()  # the verified settings are now the applied ones

    @callback
    def _reassert_page(self) -> None:
        """The device may have rebooted or been paged while HA was away."""
        if self._store.applied is None:
            return
        order = pages(self._store.applied)
        self._set_page(self.pages.page if self.pages.page in order else HOME_PAGE)
