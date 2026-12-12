"""The input collector renders on changes to required states only, debounced."""

import threading
from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.buttonplus.core.inputs import EntityState
from custom_components.buttonplus.core.requirements import Requirements
from custom_components.buttonplus.runtime.input_collector import InputCollector


@pytest.fixture
async def collector(hass: HomeAssistant):
    renders: list[int] = []
    collector = InputCollector(hass, lambda: renders.append(threading.get_ident()))
    collector.renders = renders
    yield collector
    collector.stop()


async def _set(hass: HomeAssistant, entity_id: str, state: str, **attributes) -> None:
    hass.states.async_set(entity_id, state, attributes)
    await hass.async_block_till_done()


async def _cooldown(hass: HomeAssistant, freezer) -> None:
    freezer.tick(timedelta(seconds=2))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()


async def test_only_required_entities_render(hass: HomeAssistant, collector) -> None:
    collector.track(Requirements(entities=frozenset({"sensor.t"})))
    await _set(hass, "sensor.other", "1")
    assert collector.renders == []
    await _set(hass, "sensor.t", "21.5")
    assert len(collector.renders) == 1


async def test_changes_are_handled_in_the_event_loop(hass: HomeAssistant, collector) -> None:
    collector.track(Requirements(entities=frozenset({"sensor.t"})))
    await _set(hass, "sensor.t", "21.5")
    assert collector.renders == [threading.get_ident()]


async def test_any_entity_of_a_required_domain_renders(hass: HomeAssistant, collector) -> None:
    collector.track(Requirements(domains=frozenset({"update"})))
    await _set(hass, "update.new", "on")
    assert len(collector.renders) == 1


async def test_a_burst_renders_once_more_after_the_cooldown(hass: HomeAssistant, collector, freezer) -> None:
    collector.track(Requirements(entities=frozenset({"sensor.t"})))
    for value in ("1", "2", "3"):
        await _set(hass, "sensor.t", value)
    assert len(collector.renders) == 1
    await _cooldown(hass, freezer)
    assert len(collector.renders) == 2


async def test_retracking_drops_the_old_entities(hass: HomeAssistant, collector) -> None:
    collector.track(Requirements(entities=frozenset({"sensor.a"})))
    collector.track(Requirements(entities=frozenset({"sensor.b"})))
    await _set(hass, "sensor.a", "1")
    assert collector.renders == []
    collector.track(Requirements())
    await _set(hass, "sensor.b", "1")
    assert collector.renders == []


async def test_inputs_hold_exactly_the_required_states(hass: HomeAssistant, collector) -> None:
    await _set(hass, "sensor.t", "21.5", unit_of_measurement="°C")
    await _set(hass, "sensor.other", "1")
    await _set(hass, "update.a", "on")
    collector.track(
        Requirements(entities=frozenset({"sensor.t", "sensor.missing"}), domains=frozenset({"update"}))
    )
    assert collector.inputs.states == {
        "sensor.t": EntityState("21.5", {"unit_of_measurement": "°C"}),
        "update.a": EntityState("on", {}),
    }


async def test_stop_ends_tracking(hass: HomeAssistant, collector) -> None:
    collector.track(Requirements(entities=frozenset({"sensor.t"})))
    collector.stop()
    await _set(hass, "sensor.t", "1")
    assert collector.renders == []
