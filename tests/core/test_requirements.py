"""Requirements say which HA states a device needs; Inputs carry exactly those states."""

from dataclasses import replace

from custom_components.buttonplus.core.brightness import Brightness
from custom_components.buttonplus.core.compiler import referenced_entities, requirements
from custom_components.buttonplus.core.features.home import HOME
from custom_components.buttonplus.core.inputs import EntityState, Inputs, template_problems
from custom_components.buttonplus.core.plan import Problem
from custom_components.buttonplus.core.requirements import Requirements
from custom_components.buttonplus.core.settings import (
    Condition,
    DeviceSettings,
    HomeSettings,
    Indicator,
    PressAction,
    Widget,
    default_settings,
)


def _widget(wid: str, source: str, **options) -> Widget:
    return Widget(id=wid, source=source, x=0, y=0, width=50, fontsize=3, align="left", options=options)


def test_nothing_is_required_by_default() -> None:
    assert Requirements() == Requirements(entities=frozenset(), domains=frozenset())
    assert not Requirements()


def test_requirements_combine() -> None:
    a = Requirements(entities=frozenset({"sensor.a"}))
    b = Requirements(entities=frozenset({"sensor.b"}), domains=frozenset({"update"}))
    assert a | b == Requirements(entities=frozenset({"sensor.a", "sensor.b"}), domains=frozenset({"update"}))
    assert a | b


def test_home_requires_the_entities_its_widgets_show() -> None:
    home = HomeSettings(
        widgets=(
            _widget("clock", "clock"),
            _widget("temp", "entity", entity="sensor.outdoor"),
            _widget("sky", "weather", entity="weather.home"),
            _widget("unset", "entity"),
        )
    )
    assert HOME.requirements(home) == Requirements(entities=frozenset({"sensor.outdoor", "weather.home"}))


def test_the_default_settings_need_no_entities() -> None:
    assert requirements(default_settings()) == Requirements()


def test_device_requirements_cover_every_page() -> None:
    base = default_settings()
    settings = DeviceSettings(
        general=base.general, home=HomeSettings(widgets=(_widget("t", "entity", entity="sensor.t"),))
    )
    assert requirements(settings) == Requirements(entities=frozenset({"sensor.t"}))


def test_inputs_give_states_by_entity_and_by_domain() -> None:
    a = EntityState("on", {"installed_version": "1"})
    b = EntityState("off", {})
    inputs = Inputs(states={"update.a": a, "update.b": b, "sensor.t": EntityState("21.5", {})})
    assert inputs.state("update.a") == a
    assert inputs.state("sensor.missing") is None
    assert inputs.domain("update") == {"update.a": a, "update.b": b}
    assert Inputs().domain("update") == {}


def test_templates_and_notifications_combine() -> None:
    a = Requirements(templates=frozenset({"{{ 1 }}"}))
    b = Requirements(templates=frozenset({"{{ 2 }}"}), notifications=True)
    assert a | b == Requirements(templates=frozenset({"{{ 1 }}", "{{ 2 }}"}), notifications=True)
    assert Requirements(notifications=True)
    assert a


def test_template_errors_become_problems() -> None:
    inputs = Inputs(templates={"{{ 1 }}": "1"}, template_errors={"{{ x | int }}": "no default"})
    assert inputs.template("{{ 1 }}") == "1"
    assert inputs.template("{{ x | int }}") is None
    assert template_problems(inputs) == [Problem("template_error", "{{ x | int }}")]
    assert template_problems(Inputs()) == []


def test_referenced_entities_add_action_targets_and_the_lux_sensor() -> None:
    base = default_settings()
    indicators = (
        Indicator(3, Condition("on", "light.hall"), action=PressAction("run", "script.morning")),
        Indicator(5, Condition("on", "switch.fan"), action=PressAction("toggle")),
    )
    lux = Brightness(mode="lux", sensor="sensor.lux")
    settings = DeviceSettings(
        general=replace(base.general, brightness=lux),
        home=HomeSettings(widgets=(_widget("t", "entity", entity="sensor.t"),), indicators=indicators),
    )
    expected = {"sensor.t", "light.hall", "script.morning", "switch.fan", "sensor.lux"}
    assert referenced_entities(settings) == expected
    timed = replace(settings, general=replace(base.general, brightness=replace(lux, mode="time")))
    assert "sensor.lux" not in referenced_entities(timed)
    assert referenced_entities(default_settings()) == frozenset()


def test_forecasts_combine_and_count() -> None:
    a = Requirements(forecasts=frozenset({"weather.a"}))
    assert a
    assert (a | Requirements(forecasts=frozenset({"weather.b"}))).forecasts == {"weather.a", "weather.b"}
