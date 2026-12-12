"""The input collector renders on changes to required states only, debounced."""

import threading
from datetime import timedelta

import pytest
from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.buttonplus.core.inputs import EntityState, Notification, template_problems
from custom_components.buttonplus.core.plan import Problem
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


async def test_a_template_result_change_renders(hass: HomeAssistant, collector) -> None:
    await _set(hass, "sensor.t", "20")
    collector.track(Requirements(templates=frozenset({"{{ states('sensor.t') }} C"})))
    assert collector.inputs.template("{{ states('sensor.t') }} C") == "20 C"
    await _set(hass, "sensor.t", "21")
    assert len(collector.renders) == 1
    assert collector.inputs.template("{{ states('sensor.t') }} C") == "21 C"


async def test_a_template_error_is_a_problem_not_a_crash(hass: HomeAssistant, collector) -> None:
    source = "{{ states('sensor.t') | float }}"
    await _set(hass, "sensor.t", "21")
    collector.track(Requirements(templates=frozenset({source})))
    assert collector.inputs.template(source) == "21.0"
    await _set(hass, "sensor.t", "oops")
    inputs = collector.inputs
    assert inputs.template(source) is None
    assert template_problems(inputs) == [Problem("template_error", source)]
    await _set(hass, "sensor.t", "22")
    assert collector.inputs.template_errors == {}


async def test_retracking_drops_old_templates(hass: HomeAssistant, collector) -> None:
    collector.track(Requirements(templates=frozenset({"{{ states('sensor.t') }}"})))
    collector.track(Requirements())
    await _set(hass, "sensor.t", "1")
    assert collector.renders == []
    assert collector.inputs.templates == {}


async def test_persistent_notifications_render_and_are_inputs(hass: HomeAssistant, collector) -> None:
    persistent_notification.async_create(hass, "Already there", notification_id="old")
    collector.track(Requirements(notifications=True))
    persistent_notification.async_create(hass, "Washer done", "Laundry", "washer")
    await hass.async_block_till_done()
    assert len(collector.renders) == 1
    assert collector.inputs.notifications == {
        "old": Notification("old", None, "Already there"),
        "washer": Notification("washer", "Laundry", "Washer done"),
    }
    persistent_notification.async_dismiss(hass, "washer")
    await hass.async_block_till_done()
    assert set(collector.inputs.notifications) == {"old"}


async def test_notifications_are_not_followed_unless_required(hass: HomeAssistant, collector) -> None:
    collector.track(Requirements(entities=frozenset({"sensor.t"})))
    persistent_notification.async_create(hass, "Washer done", notification_id="washer")
    await hass.async_block_till_done()
    assert collector.renders == []
    assert collector.inputs.notifications == {}


async def test_a_time_driven_template_renders_every_minute(hass: HomeAssistant, collector, freezer) -> None:
    freezer.move_to("2026-01-05 07:05:30+00:00")
    source = "{{ now().minute }}"
    collector.track(Requirements(templates=frozenset({source})))
    assert collector.inputs.template(source) == "5"
    assert collector.renders == []
    freezer.tick(timedelta(minutes=1))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert collector.inputs.template(source) == "6"
    assert len(collector.renders) == 1


@pytest.mark.parametrize(
    ("source", "result"),
    [
        ("{{ '%.2f' | format(21) }}", "21.00"),
        ("{{ '0.000010' }}", "0.000010"),
        ("{{ '[1, 2]' }}", "[1, 2]"),
    ],
)
async def test_template_results_are_the_rendered_text(hass: HomeAssistant, collector, source, result) -> None:
    collector.track(Requirements(templates=frozenset({source})))
    assert collector.inputs.template(source) == result
