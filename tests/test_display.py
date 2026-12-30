"""End to end: the applied Home clock is published once the device is seen, then once per minute."""

import asyncio
from datetime import datetime
from functools import partial
from unittest.mock import patch

import pytest
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_mqtt_message,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.buttonplus.const import CONF_BROKER, CONF_CONNECTORS, CONF_FIRMWARE, DOMAIN
from custom_components.buttonplus.core.settings import default_settings
from custom_components.buttonplus.core.topics import Press
from custom_components.buttonplus.runtime.display import _number
from custom_components.buttonplus.runtime.press_router import press_signal
from custom_components.buttonplus.runtime.publisher import Publisher
from tests.common import centred_clock, load_device_config

CLOCK = "buttonplus/btn_kitchen/displayitem/0/value/set"
SENSOR = "buttonplus/btn_kitchen/sensor/sens1"
START = datetime(2026, 12, 12, 7, 5, 42)


PUBLISHER = "custom_components.buttonplus.runtime.display.Publisher"


async def _no_wait(_seconds: float) -> None:
    """Throttling is covered by the publisher tests; here it only delays the asserts."""
    await asyncio.sleep(0)


@pytest.fixture
def settings() -> dict:
    """Applied settings; tests override this with `pytest.mark.parametrize`."""
    return default_settings().to_dict()


@pytest.fixture
async def entry(hass: HomeAssistant, hass_storage, mqtt_mock, freezer, settings):
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to(START.replace(tzinfo=dt_util.UTC))
    config = load_device_config("reference_3.1.9-V2")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Kitchen",
        unique_id="btn_918274",
        data={
            "host": "192.0.2.10",
            "macid": "btn_918274",
            "device_id": "btn_kitchen",
            CONF_CONNECTORS: config["info"]["connectors"],
            CONF_FIRMWARE: "3.1.9-V2",
            CONF_BROKER: {"host": "192.0.2.62", "port": 1883, "username": "u", "password": "p"},
        },
    )
    entry.add_to_hass(hass)
    hass_storage[f"buttonplus.settings.{entry.entry_id}"] = {
        "version": 1,
        "minor_version": 1,
        "key": f"buttonplus.settings.{entry.entry_id}",
        "data": {"draft": settings, "draft_generation": 1, "applied": settings, "applied_generation": 1},
    }
    with (
        patch("custom_components.buttonplus.runtime.DeviceClient.get_config", return_value=config),
        patch(PUBLISHER, partial(Publisher, sleep=_no_wait)),
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        yield entry
        await hass.config_entries.async_unload(entry.entry_id)


def _clock_publishes(mqtt_mock) -> list:
    return [c.args for c in mqtt_mock.async_publish.call_args_list if c.args[0] == CLOCK]


async def _tick(hass: HomeAssistant, freezer, seconds: float) -> None:
    freezer.tick(seconds)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


async def _settle(hass: HomeAssistant, entry) -> None:
    """Until the publisher has sent everything."""
    await hass.async_block_till_done(wait_background_tasks=True)
    await entry.runtime_data.display.publisher.async_wait_idle()


async def test_nothing_is_published_before_the_device_is_seen(hass: HomeAssistant, entry, mqtt_mock) -> None:
    assert _clock_publishes(mqtt_mock) == []


async def test_clock_is_published_when_the_device_is_seen(
    hass: HomeAssistant, entry, mqtt_mock, freezer
) -> None:
    async_fire_mqtt_message(hass, SENSOR, "21.486")
    await _settle(hass, entry)
    assert _clock_publishes(mqtt_mock) == [(CLOCK, "", 0, True), (CLOCK, centred_clock("07:05"), 0, False)]


async def test_clock_is_published_once_per_minute(hass: HomeAssistant, entry, mqtt_mock, freezer) -> None:
    async_fire_mqtt_message(hass, SENSOR, "21.486")
    await _settle(hass, entry)
    for _ in range(12):  # two minutes in 10 s steps, the device's sensors keep it alive
        await _tick(hass, freezer, 10)
        async_fire_mqtt_message(hass, SENSOR, "21.486")
    await _settle(hass, entry)
    assert [args[1] for args in _clock_publishes(mqtt_mock)] == [
        "",
        *map(centred_clock, ("07:05", "07:06", "07:07")),
    ]


async def test_nothing_is_published_without_applied_settings(
    hass: HomeAssistant, entry, mqtt_mock, hass_storage
) -> None:
    await hass.config_entries.async_unload(entry.entry_id)
    hass_storage[f"buttonplus.settings.{entry.entry_id}"]["data"]["applied"] = None
    hass_storage[f"buttonplus.settings.{entry.entry_id}"]["data"]["applied_generation"] = None
    mqtt_mock.async_publish.reset_mock()
    with patch(
        "custom_components.buttonplus.runtime.DeviceClient.get_config",
        return_value=load_device_config("reference_3.1.9-V2"),
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    async_fire_mqtt_message(hass, SENSOR, "21.486")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _clock_publishes(mqtt_mock) == []


PAGE_SET = "buttonplus/btn_kitchen/page/set"
PAGE_STATE = "buttonplus/btn_kitchen/page/state"


def _press(hass: HomeAssistant, button: str, event: str = "click") -> None:
    topic = f"buttonplus/btn_kitchen/button/{button}/pushbutton"
    async_fire_mqtt_message(hass, topic, f'{{"event_type": "{event}"}}')


def _page_sets(mqtt_mock) -> list:
    return [c.args for c in mqtt_mock.async_publish.call_args_list if c.args[0] == PAGE_SET]


async def _seen(hass: HomeAssistant, entry, mqtt_mock) -> None:
    """The device is seen and its resync is done; publishes so far are forgotten."""
    async_fire_mqtt_message(hass, SENSOR, "21.486")
    await hass.async_block_till_done(wait_background_tasks=True)
    await entry.runtime_data.display.sync.async_wait_idle()
    mqtt_mock.async_publish.reset_mock()


async def test_device_seen_reasserts_home(hass: HomeAssistant, entry, mqtt_mock) -> None:
    async_fire_mqtt_message(hass, SENSOR, "21.486")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _page_sets(mqtt_mock) == [(PAGE_SET, "1", 0, False)]


async def test_reboot_reasserts_the_tracked_page_if_still_configured(
    hass: HomeAssistant, entry, mqtt_mock
) -> None:
    await _seen(hass, entry, mqtt_mock)
    async_fire_mqtt_message(hass, PAGE_STATE, "7")  # not a configured page
    entry.runtime_data.display.sync.broker_reconnected()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _page_sets(mqtt_mock) == [(PAGE_SET, "1", 0, False)]


async def test_page_state_is_tracked(hass: HomeAssistant, entry, mqtt_mock) -> None:
    async_fire_mqtt_message(hass, PAGE_STATE, "2")
    await hass.async_block_till_done()
    assert entry.runtime_data.display.pages.page == 2


async def test_page_specific_press_corrects_the_page(hass: HomeAssistant, entry, mqtt_mock) -> None:
    await _seen(hass, entry, mqtt_mock)
    _press(hass, "5-2", "release")
    await hass.async_block_till_done()
    assert entry.runtime_data.display.pages.page == 2


@pytest.mark.parametrize("button", ["3-0", "4-0"])
async def test_nav_press_sets_the_page(hass: HomeAssistant, entry, mqtt_mock, button) -> None:
    await _seen(hass, entry, mqtt_mock)
    _press(hass, button)
    await hass.async_block_till_done()
    assert _page_sets(mqtt_mock) == [(PAGE_SET, "1", 0, False)]


@pytest.mark.parametrize("event", ["release", "shortpress", "longpress"])
async def test_only_click_pages(hass: HomeAssistant, entry, mqtt_mock, event) -> None:
    await _seen(hass, entry, mqtt_mock)
    _press(hass, "4-0", event)
    await hass.async_block_till_done()
    assert _page_sets(mqtt_mock) == []


async def test_other_buttons_do_not_page(hass: HomeAssistant, entry, mqtt_mock) -> None:
    await _seen(hass, entry, mqtt_mock)
    _press(hass, "5-1")
    await hass.async_block_till_done()
    assert _page_sets(mqtt_mock) == []


async def test_every_press_is_signalled(hass: HomeAssistant, entry, mqtt_mock) -> None:
    """Also presses the pipeline consumes (navigation) or that do nothing (release)."""
    received: list[tuple[str, Press]] = []
    async_dispatcher_connect(
        hass, press_signal(entry.entry_id), lambda button, press: received.append((button, press))
    )
    await _seen(hass, entry, mqtt_mock)
    _press(hass, "4-0")
    _press(hass, "5-1", "release")
    await hass.async_block_till_done()
    assert received == [("4-0", Press.CLICK), ("5-1", Press.RELEASE)]


async def test_inactivity_returns_home(hass: HomeAssistant, entry, mqtt_mock, freezer) -> None:
    await _seen(hass, entry, mqtt_mock)
    _press(hass, "5-2", "release")  # proves page 2 is showing
    await hass.async_block_till_done()
    await _tick(hass, freezer, 29)
    assert _page_sets(mqtt_mock) == []
    await _tick(hass, freezer, 2)
    assert _page_sets(mqtt_mock) == [(PAGE_SET, "1", 0, False)]


async def test_a_press_restarts_the_inactivity_timer(hass: HomeAssistant, entry, mqtt_mock, freezer) -> None:
    await _seen(hass, entry, mqtt_mock)
    _press(hass, "5-2", "release")
    await _tick(hass, freezer, 20)
    _press(hass, "5-2", "release")
    await _tick(hass, freezer, 20)
    assert _page_sets(mqtt_mock) == []
    await _tick(hass, freezer, 11)
    assert _page_sets(mqtt_mock) == [(PAGE_SET, "1", 0, False)]


async def test_home_stays_home(hass: HomeAssistant, entry, mqtt_mock, freezer) -> None:
    await _seen(hass, entry, mqtt_mock)
    _press(hass, "5-1", "release")
    await _tick(hass, freezer, 31)
    assert _page_sets(mqtt_mock) == []


async def test_inactivity_counts_real_seconds_across_a_dst_change(
    hass: HomeAssistant, entry, mqtt_mock, freezer
) -> None:
    await hass.config.async_set_time_zone("Europe/Dublin")
    freezer.move_to(datetime(2026, 10, 25, 0, 59, 50, tzinfo=dt_util.UTC))  # 01:59:50 IST
    await _seen(hass, entry, mqtt_mock)
    _press(hass, "5-2", "release")
    await _tick(hass, freezer, 31)  # clocks went back from 02:00 to 01:00 meanwhile
    assert _page_sets(mqtt_mock) == [(PAGE_SET, "1", 0, False)]


BRIGHTNESS = "buttonplus/btn_kitchen/brightness/set"
LIGHT = "buttonplus/btn_kitchen/sensor/sens2"


def _brightness(mqtt_mock) -> list:
    return [c.args[1:] for c in mqtt_mock.async_publish.call_args_list if c.args[0] == BRIGHTNESS]


def _with_brightness(**brightness) -> dict:
    data = default_settings().to_dict()
    data["general"]["brightness"].update(brightness)
    return data


async def test_device_light_sensor_sets_the_brightness(hass: HomeAssistant, entry, mqtt_mock) -> None:
    await _seen(hass, entry, mqtt_mock)
    async_fire_mqtt_message(hass, LIGHT, "50")
    await _settle(hass, entry)
    assert _brightness(mqtt_mock) == [("55", 0, True)]


async def test_small_lux_changes_publish_nothing(hass: HomeAssistant, entry, mqtt_mock) -> None:
    await _seen(hass, entry, mqtt_mock)
    async_fire_mqtt_message(hass, LIGHT, "50")
    async_fire_mqtt_message(hass, LIGHT, "55")
    await _settle(hass, entry)
    assert _brightness(mqtt_mock) == [("55", 0, True)]


@pytest.mark.parametrize("settings", [_with_brightness(sensor="sensor.lux")])
async def test_ha_light_sensor_sets_the_brightness(hass: HomeAssistant, entry, mqtt_mock) -> None:
    await _seen(hass, entry, mqtt_mock)
    async_fire_mqtt_message(hass, LIGHT, "50")  # the device's own sensor is not used
    hass.states.async_set("sensor.lux", "500")
    await _settle(hass, entry)
    assert _brightness(mqtt_mock) == [("100", 0, True)]


@pytest.mark.parametrize("settings", [_with_brightness(mode="sun")])
async def test_sun_elevation_sets_the_brightness(hass: HomeAssistant, entry, mqtt_mock) -> None:
    await _seen(hass, entry, mqtt_mock)
    hass.states.async_set("sun.sun", "above_horizon", {"elevation": 2})
    await _settle(hass, entry)
    assert _brightness(mqtt_mock) == [("55", 0, True)]


NIGHT_NOW = _with_brightness(night_off=True, day_start="08:00", night_start="07:00")  # 07:05 is night


@pytest.mark.parametrize("settings", [NIGHT_NOW])
async def test_screen_is_off_at_night(hass: HomeAssistant, entry, mqtt_mock) -> None:
    """Even before the light sensor has reported."""
    async_fire_mqtt_message(hass, SENSOR, "21.486")
    await _settle(hass, entry)
    assert _brightness(mqtt_mock) == [("0", 0, True)]


@pytest.mark.parametrize("settings", [NIGHT_NOW])
async def test_first_press_at_night_only_wakes(hass: HomeAssistant, entry, mqtt_mock, freezer) -> None:
    await _seen(hass, entry, mqtt_mock)
    async_fire_mqtt_message(hass, LIGHT, "50")
    await _settle(hass, entry)
    _press(hass, "4-0")
    await _settle(hass, entry)
    assert _page_sets(mqtt_mock) == []
    assert _brightness(mqtt_mock) == [("55", 0, True)]
    _press(hass, "4-0")
    await _settle(hass, entry)
    assert _page_sets(mqtt_mock) == [(PAGE_SET, "1", 0, False)]
    await _tick(hass, freezer, 31)
    await _settle(hass, entry)
    assert _brightness(mqtt_mock)[-1] == ("0", 0, True)


@pytest.mark.parametrize("raw", ["nan", "inf", "-inf", "x", None])
def test_unusable_readings_are_no_reading(raw) -> None:
    assert _number(raw) is None


async def test_configured_nav_buttons_page_instead_of_the_display_buttons(
    hass: HomeAssistant, entry, mqtt_mock, hass_storage
) -> None:
    await hass.config_entries.async_unload(entry.entry_id)
    data = hass_storage[f"buttonplus.settings.{entry.entry_id}"]["data"]
    data["applied"]["general"]["navigation"] = {"previous": 5, "next": 6}
    with patch(
        "custom_components.buttonplus.runtime.DeviceClient.get_config",
        return_value=load_device_config("reference_3.1.9-V2"),
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    await _seen(hass, entry, mqtt_mock)
    _press(hass, "3-0")
    await hass.async_block_till_done()
    assert _page_sets(mqtt_mock) == []
    _press(hass, "6-0")
    await hass.async_block_till_done()
    assert _page_sets(mqtt_mock) == [(PAGE_SET, "1", 0, False)]


@pytest.fixture
def not_started(hass: HomeAssistant) -> None:
    hass.set_state(CoreState.not_running)


async def test_nothing_is_rendered_before_ha_has_started(
    hass: HomeAssistant, not_started, entry, mqtt_mock
) -> None:
    async_fire_mqtt_message(hass, SENSOR, "21.486")
    await _settle(hass, entry)
    assert _clock_publishes(mqtt_mock) == []
    hass.set_state(CoreState.running)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await _settle(hass, entry)
    assert _clock_publishes(mqtt_mock) == [(CLOCK, "", 0, True), (CLOCK, centred_clock("07:05"), 0, False)]


@pytest.mark.parametrize(
    "settings",
    [
        {
            **default_settings().to_dict(),
            "home": {
                "widgets": [
                    {
                        "id": "temp",
                        "source": "entity",
                        "x": 0,
                        "y": 0,
                        "width": 100,
                        "fontsize": 3,
                        "align": "left",
                        "options": {"entity": "sensor.outdoor"},
                    }
                ]
            },
        }
    ],
)
async def test_only_required_entities_render(hass: HomeAssistant, entry, freezer) -> None:
    display = entry.runtime_data.display
    with patch.object(type(display), "render", autospec=True) as render:
        hass.states.async_set("sensor.unrelated", "1")
        await hass.async_block_till_done()
        assert render.call_count == 0
        hass.states.async_set("sensor.outdoor", "4.5")
        await hass.async_block_till_done()
        assert render.call_count == 1
    assert display.inputs.state("sensor.outdoor").state == "4.5"


ENTITY_SETTINGS = {
    **default_settings().to_dict(),
    "home": {
        "widgets": [
            {
                "id": "temp",
                "source": "entity",
                "x": 0,
                "y": 0,
                "width": 100,
                "fontsize": 3,
                "align": "left",
                "options": {"entity": "sensor.outdoor", "round": 1},
            }
        ]
    },
}


@pytest.mark.parametrize("settings", [ENTITY_SETTINGS])
async def test_entity_widget_publishes_the_rounded_state(
    hass: HomeAssistant, entry, mqtt_mock, freezer
) -> None:
    await _seen(hass, entry, mqtt_mock)
    hass.states.async_set("sensor.outdoor", "4.46")
    await _settle(hass, entry)
    assert _clock_publishes(mqtt_mock)[-1] == (CLOCK, "4.5", 0, True)
    hass.states.async_set("sensor.outdoor", "unavailable")
    await _tick(hass, freezer, 2)  # past the input cooldown
    await _settle(hass, entry)
    assert _clock_publishes(mqtt_mock)[-1] == (CLOCK, "--", 0, True)


TIME_AND_DATE = {
    **default_settings().to_dict(),
    "home": {
        "widgets": [
            {"id": "time", "source": "clock", "x": 0, "y": 0, "width": 100, "fontsize": 5, "align": "center"},
            {
                "id": "date",
                "source": "clock",
                "x": 0,
                "y": 50,
                "width": 100,
                "fontsize": 3,
                "align": "center",
                "options": {"format": "date"},
            },
        ]
    },
}
DATE = "buttonplus/btn_kitchen/displayitem/1/value/set"


@pytest.mark.parametrize("settings", [TIME_AND_DATE])
async def test_a_minute_tick_publishes_only_what_changed(
    hass: HomeAssistant, entry, mqtt_mock, freezer
) -> None:
    await _seen(hass, entry, mqtt_mock)
    await _tick(hass, freezer, 60)
    await _settle(hass, entry)
    published = [c.args[:2] for c in mqtt_mock.async_publish.call_args_list if c.args[0] in (CLOCK, DATE)]
    assert published == [(CLOCK, centred_clock("07:06"))]


def _with_action(action: dict) -> dict:
    data = default_settings().to_dict()
    data["home"]["indicators"] = [
        {"button": 5, "condition": {"kind": "on", "entity": "light.kitchen"}, "action": action}
    ]
    return data


@pytest.mark.parametrize("settings", [_with_action({"kind": "toggle"})])
async def test_an_indicator_click_toggles_its_entity(hass: HomeAssistant, entry, mqtt_mock) -> None:
    calls = async_mock_service(hass, "homeassistant", "toggle")
    await _seen(hass, entry, mqtt_mock)
    _press(hass, "5-1", "release")
    _press(hass, "5-1")
    await hass.async_block_till_done()
    assert [(c.service, c.data, c.context is not None) for c in calls] == [
        ("toggle", {"entity_id": "light.kitchen"}, True)
    ]


@pytest.mark.parametrize("settings", [_with_action({"kind": "run", "entity": "script.missing"})])
async def test_a_failing_action_is_logged(hass: HomeAssistant, entry, mqtt_mock, caplog) -> None:
    await _seen(hass, entry, mqtt_mock)
    _press(hass, "5-1")
    await hass.async_block_till_done()
    assert "script.turn_on on script.missing failed" in caplog.text


DOOR_WALL = "buttonplus/btn_kitchen/button/5-1/led/wall/rgb/set"


DOOR_TRIGGER = '{"attribute": "", "entity": "binary_sensor.door", "kind": "on"}'


def _with_press_rule() -> dict:
    data = default_settings().to_dict()
    data["general"]["notifications"] = [
        {"id": "door", "trigger": {"kind": "on", "entity": "binary_sensor.door"}, "clear": "press"}
    ]
    return data


def _last(mqtt_mock, topic: str) -> str | None:
    payloads = [c.args[1] for c in mqtt_mock.async_publish.call_args_list if c.args[0] == topic]
    return payloads[-1] if payloads else None


@pytest.mark.parametrize("settings", [_with_press_rule()])
async def test_a_press_acknowledges_a_press_rule_and_the_ack_is_stored(
    hass: HomeAssistant, entry, mqtt_mock, freezer, hass_storage
) -> None:
    await _seen(hass, entry, mqtt_mock)
    hass.states.async_set("binary_sensor.door", "on")
    await _tick(hass, freezer, 2)
    hass.states.async_set("binary_sensor.door", "off")
    await _tick(hass, freezer, 2)
    await _settle(hass, entry)
    assert _last(mqtt_mock, DOOR_WALL) == "#FF0000"  # latched after the door closed

    _press(hass, "6-1")
    await _tick(hass, freezer, 2)
    await _settle(hass, entry)
    assert _last(mqtt_mock, DOOR_WALL) == "#000000"
    assert _page_sets(mqtt_mock) == []  # the press only acknowledged
    assert hass_storage[f"buttonplus.notices.{entry.entry_id}"]["data"] == {
        "door": {"pending": False, "seen": [], "trigger": DOOR_TRIGGER}
    }


@pytest.mark.parametrize("settings", [_with_press_rule()])
async def test_an_ack_survives_a_restart(
    hass: HomeAssistant, entry, mqtt_mock, freezer, hass_storage
) -> None:
    await hass.config_entries.async_unload(entry.entry_id)
    hass_storage[f"buttonplus.notices.{entry.entry_id}"] = {
        "version": 1,
        "key": f"buttonplus.notices.{entry.entry_id}",
        "data": {"door": {"pending": False, "seen": ["on"]}},
    }
    hass.states.async_set("binary_sensor.door", "on")
    with (
        patch(
            "custom_components.buttonplus.runtime.DeviceClient.get_config",
            return_value=load_device_config("reference_3.1.9-V2"),
        ),
        patch(PUBLISHER, partial(Publisher, sleep=_no_wait)),
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    await _seen(hass, entry, mqtt_mock)
    await entry.runtime_data.display.publisher.async_wait_idle()
    assert entry.runtime_data.display.notices["door"].pending is False
    hass.states.async_set("binary_sensor.door", "off")
    await _tick(hass, freezer, 2)
    hass.states.async_set("binary_sensor.door", "on")
    await _tick(hass, freezer, 2)
    await _settle(hass, entry)
    assert _last(mqtt_mock, DOOR_WALL) == "#FF0000"  # re-triggered


def _with_lights_page() -> dict:
    s = default_settings().to_dict()
    s["pages"] = [
        {
            "id": "lights",
            "type": "lights",
            "config": {
                "dim_entity": "light.room",
                "dim_step": 10,
                "buttons": [
                    {
                        "button": 5,
                        "kind": "scenes",
                        "entity": "",
                        "scenes": ["scene.relax", "scene.bright"],
                        "label": "",
                        "color": "#FFCC00",
                    },
                    {
                        "button": 6,
                        "kind": "light",
                        "entity": "light.island",
                        "scenes": [],
                        "label": "",
                        "color": "#00FF00",
                    },
                    {
                        "button": 7,
                        "kind": "dim_up",
                        "entity": "",
                        "scenes": [],
                        "label": "",
                        "color": "#FFCC00",
                    },
                ],
            },
        }
    ]
    return s


@pytest.mark.parametrize("settings", [_with_lights_page()])
async def test_lights_page_end_to_end(hass: HomeAssistant, entry, mqtt_mock, freezer) -> None:
    scene_calls = async_mock_service(hass, "scene", "turn_on")
    toggle_calls = async_mock_service(hass, "light", "toggle")
    dim_calls = async_mock_service(hass, "light", "turn_on")
    hass.states.async_set("scene.relax", "2026-01-01", {"friendly_name": "Relax"})
    hass.states.async_set("scene.bright", "2026-01-01", {"friendly_name": "Bright"})
    hass.states.async_set("light.island", "on", {"friendly_name": "Island", "brightness": 128})
    hass.states.async_set("light.room", "on", {"friendly_name": "Room", "brightness": 200})

    await _seen(hass, entry, mqtt_mock)
    await _settle(hass, entry)

    # Cycle scenes on button 5-2
    _press(hass, "5-2")
    await hass.async_block_till_done()
    await _settle(hass, entry)
    assert [c.data["entity_id"] for c in scene_calls] == ["scene.relax"]
    assert _last(mqtt_mock, "buttonplus/btn_kitchen/button/5-2/led/front/rgb/set") == "#FFCC00"

    _press(hass, "5-2")
    await hass.async_block_till_done()
    assert [c.data["entity_id"] for c in scene_calls] == ["scene.relax", "scene.bright"]

    # Toggle light on button 6-2
    _press(hass, "6-2")
    await hass.async_block_till_done()
    assert [c.data["entity_id"] for c in toggle_calls] == ["light.island"]

    # Dim + on button 7-2 (click + longpress repeat)
    _press(hass, "7-2")
    await hass.async_block_till_done()
    await _tick(hass, freezer, 1)
    async_fire_mqtt_message(
        hass, "buttonplus/btn_kitchen/button/7-2/pushbutton", '{"event_type":"longpress"}'
    )
    await hass.async_block_till_done()
    assert [(c.data["entity_id"], c.data["brightness_step_pct"]) for c in dim_calls] == [
        ("light.room", 10),
        ("light.room", 10),
    ]
