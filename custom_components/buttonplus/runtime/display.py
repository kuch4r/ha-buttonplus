"""HA glue for what the device shows: render the applied settings, publish over MQTT, resync.

Nothing is rendered before HA has started, so restored states are not published as unknown,
nor before settings were applied, because until then the device has none of our display items.
Brightness joins the rendered topics, so it is resynced like the rest.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components import mqtt
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.core import State as HAState
from homeassistant.helpers.event import async_track_point_in_time, async_track_state_change_event
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from ..const import CONF_DEVICE_ID
from ..core.apply_state import Machine, State
from ..core.brightness import Inputs, level, light_sensor, manual_until, screen_off
from ..core.compiler import pages as compiled_pages
from ..core.compiler import requirements
from ..core.features.lights import reconcile_local as reconcile_lights_local
from ..core.features.thermostat import reconcile_local
from ..core.inputs import Inputs as StateInputs
from ..core.navigation import HOME_PAGE, pages, return_home_at
from ..core.notifications import Notice, acknowledge, advance, pending_ack
from ..core.render import render
from ..core.settings import LightsSettings, ThermostatSettings
from ..core.topics import Topics, parse_press
from ..store import NoticeStore, SettingsStore
from . import DeviceRuntime
from .device_state import DeviceState
from .input_collector import InputCollector
from .page_tracker import PageTracker
from .press_router import PressRouter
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
        self._inactivity: CALLBACK_TYPE | None = None
        self.pages = PageTracker()
        self.presses = PressRouter(
            hass, entry.entry_id, self.pages, self.set_page, self._wake, self._acknowledge, self._set_local
        )
        self._local: dict[str, dict[str, Any]] = {}
        self._inputs = Inputs()
        self._level: int | None = None  # last level with the screen on
        self._awake_until: datetime | None = None
        self._manual: tuple[int, datetime] | None = None  # a level set by hand, held until
        self.brightness: int | None = None  # the level last rendered
        self._brightness_listeners: list[Callable[[], None]] = []
        self._untrack_inputs: CALLBACK_TYPE | None = None
        self._started = False
        self._input_listeners: list[Callable[[], None]] = []
        self._collector = InputCollector(hass, lambda: self._inputs_changed())
        self._notice_store = NoticeStore(hass, entry.entry_id)
        self.notices: dict[str, Notice] = {}

    async def async_start(self) -> None:
        self.notices = await self._notice_store.async_load()
        for topic in self.topics.subscriptions:
            self._unsubs.append(await mqtt.async_subscribe(self._hass, topic, self._message))
        self._unsubs.append(self._runtime.async_add_listener(self._online_changed))
        self._unsubs.append(mqtt.async_subscribe_connection_status(self._hass, self._broker_changed))
        self._unsubs.append(self.state.add_listener(self._state_changed))
        self._unsubs.append(async_at_started(self._hass, self._ha_started))

    @callback
    def _ha_started(self, _hass: HomeAssistant) -> None:
        self._started = True
        self._track_inputs()
        self._inputs_changed()

    @callback
    def async_stop(self) -> None:
        self.sync.stop()
        if self._timer:
            self._timer()
            self._timer = None
        self._cancel_inactivity()
        self._collector.stop()
        if self._untrack_inputs:
            self._untrack_inputs()
            self._untrack_inputs = None
        while self._unsubs:
            self._unsubs.pop()()

    @callback
    def render(self, _now: datetime | None = None) -> None:
        if self._timer:
            self._timer()
            self._timer = None
        if not self._started or self._store.applied is None:
            return
        now = dt_util.now()
        if self._manual and now >= self._manual[1]:
            self._manual = None
        self._advance_notices()
        self._reconcile_local()
        result = render(
            self._store.applied,
            self._runtime.layout,
            self.topics,
            now,
            self.inputs,
            self.notices,
            self._local,
        )
        desired = dict(result.desired)
        bright = level(
            self._store.applied.general.brightness,
            self._inputs,
            now,
            current=self._level,
            awake_until=self._awake_until,
            manual=self._manual[0] if self._manual else None,
            manual_until=self._manual[1] if self._manual else None,
        )
        if bright.value != self.brightness:
            self.brightness = bright.value
            for listener in list(self._brightness_listeners):
                listener()
        if bright.value is not None:
            desired[self.topics.brightness_set] = str(bright.value)
            if bright.value and self._manual is None:  # a held level must not bias the automatic one
                self._level = bright.value
        self.publisher.update(desired, result.volatile)
        wakeups = [w for w in (result.next_wakeup, bright.next_wakeup) if w is not None]
        if wakeups:
            self._timer = async_track_point_in_time(self._hass, self.render, min(wakeups))

    async def _async_send(self, topic: str, payload: str, retain: bool) -> None:
        await mqtt.async_publish(self._hass, topic, payload, qos=0, retain=retain)

    @callback
    def _message(self, msg: mqtt.ReceiveMessage) -> None:
        self.sync.device_message()
        if msg.topic == self.topics.page_state:
            self.pages.state(str(msg.payload))
        elif msg.topic == self._device_light_topic():
            self._set_input(lux=_number(str(msg.payload)))
        button = self.topics.button_of(msg.topic)
        if button is None or (press := parse_press(str(msg.payload))) is None:
            return
        self._restart_inactivity()
        acting = self.state.machine.publishing
        applied = self._store.applied
        dark = applied is not None and screen_off(
            applied.general.brightness,
            dt_util.now(),
            awake_until=self._awake_until,
            manual_until=self._manual[1] if self._manual else None,
        )
        ack = pending_ack(applied.general.notifications, self.inputs, self.notices) if applied else None
        self.presses.handle(
            button,
            press,
            self._runtime.layout,
            applied if acting else None,
            screen_off=dark,
            pending_ack=ack,
            inputs=self.inputs,
            local=self._local,
        )

    @property
    def inputs(self) -> StateInputs:
        """The HA states the applied pages need."""
        return self._collector.inputs

    @property
    def applied(self) -> bool:
        """Whether settings were applied: before that the device has none of our output."""
        return self._store.applied is not None

    @callback
    def set_brightness(self, value: int) -> None:
        """Hold a level set by hand for five minutes."""
        assert self._store.applied is not None
        self._manual = (value, manual_until(dt_util.now()))
        self.render()

    def add_inputs_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Called when `inputs` may have changed, so a preview can show the new values."""
        self._input_listeners.append(listener)
        return lambda: self._input_listeners.remove(listener)

    @callback
    def _inputs_changed(self) -> None:
        self.render()
        for listener in list(self._input_listeners):
            listener()

    def add_brightness_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._brightness_listeners.append(listener)
        return lambda: self._brightness_listeners.remove(listener)

    @callback
    def _advance_notices(self) -> None:
        assert self._store.applied is not None
        notices = advance(self._store.applied.general.notifications, self.notices, self.inputs)
        if notices != self.notices:
            self._set_notices(notices)

    @callback
    def _set_notices(self, notices: dict[str, Notice]) -> None:
        self.notices = notices
        self._notice_store.save(notices)

    @callback
    def _acknowledge(self, rule_id: str) -> None:
        """A press cleared the shown rule; it stays hidden until its trigger fires anew."""
        self._set_notices(acknowledge(self.notices, rule_id))
        self._inputs_changed()  # so an open preview shows it cleared too

    @callback
    def _set_local(self, page: str, value: Mapping[str, Any]) -> None:
        self._local[page] = dict(value)
        self.render()

    @callback
    def _reconcile_local(self) -> None:
        assert self._store.applied is not None
        now = dt_util.utcnow()
        for page in compiled_pages(self._store.applied):
            if isinstance(page.config, ThermostatSettings) and page.ref in self._local:
                self._local[page.ref] = reconcile_local(page.config, self.inputs, self._local[page.ref])
            elif isinstance(page.config, LightsSettings) and page.ref in self._local:
                self._local[page.ref] = reconcile_lights_local(
                    page.config, self.inputs, self._local[page.ref], now=now
                )

    @callback
    def _wake(self) -> None:
        """First press with the screen off: light it for the inactivity timeout (or 30 s)."""
        assert self._store.applied is not None
        seconds = self._store.applied.general.inactivity_timeout or 30
        self._awake_until = dt_util.utcnow() + timedelta(seconds=seconds)
        self.render()

    def _device_light_topic(self) -> str | None:
        applied = self._store.applied
        if applied is None or applied.general.brightness.sensor is not None:
            return None
        sensor = light_sensor(self._runtime.config) if self._runtime.config else None
        return self.topics.sensor(sensor) if sensor else None

    @callback
    def _track_inputs(self) -> None:
        """Follow the HA states the applied pages and brightness settings need."""
        if self._untrack_inputs:
            self._untrack_inputs()
            self._untrack_inputs = None
        applied = self._store.applied
        if not self._started or applied is None:
            return
        self._collector.track(requirements(applied))
        brightness = applied.general.brightness
        if brightness.mode == "sun":
            entity, read = "sun.sun", _elevation
        elif brightness.mode == "lux" and brightness.sensor is not None:
            entity, read = brightness.sensor, _lux
        else:
            return

        @callback
        def changed(event: Event[EventStateChangedData]) -> None:
            read(self, event.data["new_state"])

        read(self, self._hass.states.get(entity))
        self._untrack_inputs = async_track_state_change_event(self._hass, entity, changed)

    @callback
    def _set_input(self, **values: float | None) -> None:
        inputs = Inputs(**{**self._inputs.__dict__, **values})
        if inputs != self._inputs:
            self._inputs = inputs
            self.render()

    @property
    def page_order(self) -> tuple[int, ...]:
        """Configured pages in navigation order; none before settings were applied."""
        return pages(self._store.applied) if self._store.applied else ()

    @callback
    def set_page(self, page: int) -> None:
        self.pages.page = page
        if page != HOME_PAGE:
            self._restart_inactivity()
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
            self._track_inputs()
            self._inputs_changed()  # the verified settings are now the applied ones

    @callback
    def _reassert_page(self) -> None:
        """The device may have rebooted or been paged while HA was away."""
        if self._store.applied is None:
            return
        order = pages(self._store.applied)
        self.set_page(self.pages.page if self.pages.page in order else HOME_PAGE)

    @callback
    def _restart_inactivity(self) -> None:
        self._cancel_inactivity()
        if self._store.applied is None:
            return
        due = return_home_at(dt_util.utcnow(), self._store.applied.general.inactivity_timeout)
        if due is not None:
            self._inactivity = async_track_point_in_time(self._hass, self._return_home, due)

    @callback
    def _cancel_inactivity(self) -> None:
        if self._inactivity:
            self._inactivity()
            self._inactivity = None

    @callback
    def _return_home(self, _now: datetime) -> None:
        self._inactivity = None
        if self.state.machine.publishing and self.pages.page != HOME_PAGE:
            self.set_page(HOME_PAGE)


def _number(value: str | None) -> float | None:
    """A finite reading, else None: a NaN from a sensor must not reach the level maths."""
    try:
        number = float(value) if value is not None else None
    except ValueError:
        return None
    return number if number is not None and math.isfinite(number) else None


def _lux(display: DisplayOutput, state: HAState | None) -> None:
    usable = state is not None and state.state not in (STATE_UNKNOWN, STATE_UNAVAILABLE)
    display._set_input(lux=_number(state.state) if usable else None)


def _elevation(display: DisplayOutput, state: HAState | None) -> None:
    elevation = state.attributes.get("elevation") if state is not None else None
    display._set_input(elevation=_number(str(elevation)) if isinstance(elevation, int | float) else None)
