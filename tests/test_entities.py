"""Per-device entities: one event entity per button and the active page select."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.const import STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import async_fire_mqtt_message, async_fire_time_changed

from custom_components.buttonplus.core.apply_state import Event
from tests.common import load_device_config
from tests.test_display import (  # noqa: F401
    LIGHT,
    PAGE_SET,
    PAGE_STATE,
    SENSOR,
    _brightness,
    _page_sets,
    _press,
    _settle,
    entry,
    settings,
)

PAGE = "select.kitchen_page"


def _buttons(hass: HomeAssistant, entry) -> list[str]:  # noqa: F811
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    return sorted(e.entity_id for e in entities if e.domain == "event")


async def test_one_event_entity_per_button(hass: HomeAssistant, entry) -> None:  # noqa: F811
    # reference layout [0, 3, 1, 1]: display on connector 2, bars on 3 and 4
    assert _buttons(hass, entry) == [f"event.kitchen_button_{n}" for n in (3, 4, 5, 6, 7, 8)]


async def test_short_press_fires_press_with_the_page(hass: HomeAssistant, entry) -> None:  # noqa: F811
    for event in ("click", "release", "shortpress"):
        _press(hass, "5-1", event)
    await hass.async_block_till_done()
    state = hass.states.get("event.kitchen_button_5")
    assert state.attributes["event_type"] == "press"
    assert state.attributes["page"] == 1


async def test_long_press_fires_once(hass: HomeAssistant, entry) -> None:  # noqa: F811
    _press(hass, "5-1", "click")
    _press(hass, "5-1", "longpress")
    await hass.async_block_till_done()
    first = hass.states.get("event.kitchen_button_5")
    assert first.attributes["event_type"] == "long_press"
    _press(hass, "5-1", "longpress")
    _press(hass, "5-1", "release")
    await hass.async_block_till_done()
    assert hass.states.get("event.kitchen_button_5").state == first.state


async def test_navigation_presses_are_events_too(hass: HomeAssistant, entry) -> None:  # noqa: F811
    _press(hass, "4-0", "shortpress")
    await hass.async_block_till_done()
    state = hass.states.get("event.kitchen_button_4")
    assert state.attributes["event_type"] == "press"
    assert state.attributes["page"] == 0


async def test_page_select_follows_the_device(hass: HomeAssistant, entry) -> None:  # noqa: F811
    assert hass.states.get(PAGE).state == STATE_UNKNOWN
    async_fire_mqtt_message(hass, PAGE_STATE, "1")
    await hass.async_block_till_done()
    state = hass.states.get(PAGE)
    assert state.state == "home"
    assert state.attributes["options"] == ["home"]


async def test_selecting_a_page_publishes_page_set(hass: HomeAssistant, entry, mqtt_mock) -> None:  # noqa: F811
    async_fire_mqtt_message(hass, SENSOR, "21.486")
    await _settle(hass, entry)
    mqtt_mock.async_publish.reset_mock()
    await hass.services.async_call(
        "select", "select_option", {"entity_id": PAGE, "option": "home"}, blocking=True
    )
    await hass.async_block_till_done()
    assert _page_sets(mqtt_mock) == [(PAGE_SET, "1", 0, False)]
    assert hass.states.get(PAGE).state == "home"


async def test_page_cannot_be_selected_while_detached(hass: HomeAssistant, entry) -> None:  # noqa: F811
    async_fire_mqtt_message(hass, SENSOR, "21.486")
    await hass.async_block_till_done()
    entry.runtime_data.display.state.fire(Event.DETACH)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "select", "select_option", {"entity_id": PAGE, "option": "home"}, blocking=True
        )


async def test_a_new_module_adds_its_button_events(hass: HomeAssistant, entry) -> None:  # noqa: F811
    config = load_device_config("reference_3.1.9-V2")
    config["info"]["connectors"][0]["type"] = 1  # a bar plugged into the empty connector 1
    with patch("custom_components.buttonplus.runtime.DeviceClient.get_config", return_value=config):
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert "event.kitchen_button_1" in _buttons(hass, entry)


NUMBER = "number.kitchen_brightness"


async def _seen(hass: HomeAssistant, entry, mqtt_mock) -> None:  # noqa: F811
    async_fire_mqtt_message(hass, SENSOR, "21.486")
    await _settle(hass, entry)
    mqtt_mock.async_publish.reset_mock()


async def test_brightness_number_shows_the_level_sent(hass: HomeAssistant, entry, mqtt_mock) -> None:  # noqa: F811
    assert hass.states.get(NUMBER).state == STATE_UNKNOWN
    await _seen(hass, entry, mqtt_mock)
    async_fire_mqtt_message(hass, LIGHT, "50")
    await _settle(hass, entry)
    assert hass.states.get(NUMBER).state == "55"


async def test_setting_the_brightness_holds_it(hass: HomeAssistant, entry, mqtt_mock) -> None:  # noqa: F811
    await _seen(hass, entry, mqtt_mock)
    async_fire_mqtt_message(hass, LIGHT, "50")
    await _settle(hass, entry)
    await hass.services.async_call("number", "set_value", {"entity_id": NUMBER, "value": 30}, blocking=True)
    await _settle(hass, entry)
    assert hass.states.get(NUMBER).state == "30"
    async_fire_mqtt_message(hass, LIGHT, "500")  # held: the light sensor no longer moves it
    await _settle(hass, entry)
    assert _brightness(mqtt_mock) == [("55", 0, True), ("30", 0, True)]


async def test_brightness_cannot_be_set_while_detached(hass: HomeAssistant, entry) -> None:  # noqa: F811
    async_fire_mqtt_message(hass, SENSOR, "21.486")
    await hass.async_block_till_done()
    entry.runtime_data.display.state.fire(Event.DETACH)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "number", "set_value", {"entity_id": NUMBER, "value": 30}, blocking=True
        )


async def test_automatic_brightness_resumes_after_the_hold(
    hass: HomeAssistant,
    entry,  # noqa: F811
    mqtt_mock,
    freezer,
) -> None:
    await _seen(hass, entry, mqtt_mock)
    async_fire_mqtt_message(hass, LIGHT, "50")
    await _settle(hass, entry)
    await hass.services.async_call("number", "set_value", {"entity_id": NUMBER, "value": 52}, blocking=True)
    await _settle(hass, entry)
    freezer.tick(timedelta(minutes=4))
    async_fire_time_changed(hass)
    await _settle(hass, entry)
    assert hass.states.get(NUMBER).state == "52"
    freezer.tick(timedelta(minutes=1, seconds=1))  # the hold lasts five minutes
    async_fire_time_changed(hass)
    await _settle(hass, entry)
    assert hass.states.get(NUMBER).state == "55"


async def test_brightness_cannot_be_set_before_the_first_apply(
    hass: HomeAssistant,
    entry,  # noqa: F811
    hass_storage,
) -> None:
    await hass.config_entries.async_unload(entry.entry_id)
    hass_storage[f"buttonplus.settings.{entry.entry_id}"]["data"]["applied"] = None
    hass_storage[f"buttonplus.settings.{entry.entry_id}"]["data"]["applied_generation"] = None
    with patch(
        "custom_components.buttonplus.runtime.DeviceClient.get_config",
        return_value=load_device_config("reference_3.1.9-V2"),
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    async_fire_mqtt_message(hass, SENSOR, "21.486")
    await hass.async_block_till_done()
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "number", "set_value", {"entity_id": NUMBER, "value": 30}, blocking=True
        )
