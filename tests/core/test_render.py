"""Rendering is pure: settings + layout + `now` -> desired topics and the next time to render."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.buttonplus.core.compiler import display_items
from custom_components.buttonplus.core.inputs import EntityState, Inputs
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.render import PLACEHOLDER, render
from custom_components.buttonplus.core.settings import DeviceSettings, default_settings
from custom_components.buttonplus.core.topics import Topics
from tests.common import centred_clock, load_device_config, without_leds

LAYOUT = parse_layout(load_device_config("reference_3.1.9-V2")["info"])
TOPICS = Topics("btn_kitchen")
NOW = datetime(2026, 12, 12, 7, 5, 42, tzinfo=UTC)


def _with_widgets(*widgets: dict) -> DeviceSettings:
    data = default_settings().to_dict()
    data["home"]["widgets"] = list(widgets)
    return DeviceSettings.from_dict(data)


def _widget(widget_id: str, source: str, **options) -> dict:
    return {
        "id": widget_id,
        "source": source,
        "x": 0,
        "y": 0,
        "width": 50,
        "fontsize": 3,
        "align": "left",
        "options": options,
    }


def test_default_clock_shows_hours_and_minutes() -> None:
    result = render(default_settings(), LAYOUT, TOPICS, NOW)
    assert without_leds(result.desired) == {TOPICS.item_value_set("0"): centred_clock("07:05")}


def test_clock_is_volatile() -> None:
    """Not retained: a device rebooting while HA is down shows no time rather than a frozen one."""
    assert render(default_settings(), LAYOUT, TOPICS, NOW).volatile == {TOPICS.item_value_set("0")}


def test_next_render_is_at_the_next_minute() -> None:
    result = render(default_settings(), LAYOUT, TOPICS, NOW)
    assert result.next_wakeup == datetime(2026, 12, 12, 7, 6, tzinfo=UTC)


def test_the_clock_changes_once_per_minute() -> None:
    first = render(default_settings(), LAYOUT, TOPICS, NOW)
    same_minute = render(default_settings(), LAYOUT, TOPICS, NOW + timedelta(seconds=10))
    next_minute = render(default_settings(), LAYOUT, TOPICS, first.next_wakeup)
    assert same_minute.desired == first.desired
    assert without_leds(next_minute.desired) == {TOPICS.item_value_set("0"): centred_clock("07:06")}


def test_clock_format_option() -> None:
    settings = _with_widgets(_widget("date", "clock", format="%d.%m"))
    assert without_leds(render(settings, LAYOUT, TOPICS, NOW).desired) == {
        TOPICS.item_value_set("0"): "12.12"
    }


def test_clock_uses_its_display_item_slot() -> None:
    settings = _with_widgets(_widget("other", "entity"), _widget("clock", "clock"))
    assert render(settings, LAYOUT, TOPICS, NOW).desired[TOPICS.item_value_set("1")] == "07:05"


def test_without_a_clock_there_is_no_wakeup() -> None:
    result = render(_with_widgets(_widget("other", "entity")), LAYOUT, TOPICS, NOW)
    assert result.next_wakeup is None


def test_no_display_no_output() -> None:
    no_display = parse_layout({"connectors": [{"connector": 1, "type": 1}]})
    result = render(default_settings(), no_display, TOPICS, NOW)
    assert without_leds(result.desired) == {}
    assert result.next_wakeup is None


DUBLIN = ZoneInfo("Europe/Dublin")  # 2026-10-25: 02:00 IST falls back to 01:00 GMT


def test_next_render_follows_the_repeated_hour_at_fall_back() -> None:
    first_0159 = datetime(2026, 10, 25, 1, 59, 30, tzinfo=DUBLIN)
    result = render(default_settings(), LAYOUT, TOPICS, first_0159)
    assert result.next_wakeup == datetime(2026, 10, 25, 1, 0, tzinfo=UTC)


def test_next_render_is_in_the_future_during_the_repeated_hour() -> None:
    second_0130 = datetime(2026, 10, 25, 1, 30, 30, tzinfo=DUBLIN, fold=1)
    result = render(default_settings(), LAYOUT, TOPICS, second_0130)
    assert result.next_wakeup == datetime(2026, 10, 25, 1, 31, tzinfo=UTC)
    assert without_leds(result.desired) == {TOPICS.item_value_set("0"): centred_clock("01:30")}


VALUE = TOPICS.item_value_set("0")


def _entity(state: str = "21.486", **options) -> tuple[DeviceSettings, Inputs]:
    settings = _with_widgets(_widget("temp", "entity", entity="sensor.outdoor", **options))
    attributes = {"unit_of_measurement": "°C", "humidity": 61.25, "condition": "Clear", "on": True}
    return settings, Inputs(states={"sensor.outdoor": EntityState(state, attributes)})


def _value(settings: DeviceSettings, inputs: Inputs) -> str:
    return render(settings, LAYOUT, TOPICS, NOW, inputs).desired[VALUE]


def test_entity_state_is_the_value() -> None:
    assert _value(*_entity()) == "21.486"


def test_entity_value_is_retained() -> None:
    """Unlike the clock, a state is still true after a reboot without HA."""
    settings, inputs = _entity()
    assert render(settings, LAYOUT, TOPICS, NOW, inputs).volatile == frozenset()


def test_entity_value_does_not_wake_the_renderer() -> None:
    settings, inputs = _entity()
    assert render(settings, LAYOUT, TOPICS, NOW, inputs).next_wakeup is None


@pytest.mark.parametrize(
    ("state", "places", "shown"),
    [
        ("21.486", 1, "21.5"),
        ("21.45", 1, "21.5"),  # half up, like people expect, not half even
        ("21.486", 0, "21"),
        ("-0.04", 1, "-0.0"),
        ("7", 2, "7.00"),
        ("on", 1, "on"),
        ("nan", 1, "nan"),
        ("21.486", 10**9, "21.486"),  # more places than Decimal can hold
    ],
)
def test_rounding(state: str, places: int, shown: str) -> None:
    assert _value(*_entity(state, round=places)) == shown


def test_an_attribute_instead_of_the_state() -> None:
    assert _value(*_entity(attribute="humidity", round=1)) == "61.3"


def test_text_and_boolean_attributes_are_not_rounded() -> None:
    assert _value(*_entity(attribute="condition", round=1)) == "Clear"
    assert _value(*_entity(attribute="on", round=1)) == "True"


@pytest.mark.parametrize("state", ["unavailable", "unknown"])
def test_no_state_shows_the_placeholder(state: str) -> None:
    assert _value(*_entity(state)) == PLACEHOLDER


def test_a_missing_entity_shows_the_placeholder() -> None:
    settings, _ = _entity()
    assert _value(settings, Inputs()) == PLACEHOLDER


def test_a_missing_attribute_shows_the_placeholder() -> None:
    assert _value(*_entity(attribute="pressure")) == PLACEHOLDER


def test_an_unavailable_entity_keeps_its_attribute() -> None:
    """HA drops attributes of an unavailable entity, so one that is still there is current."""
    assert _value(*_entity("unavailable", attribute="humidity")) == "61.25"


def test_unit_and_label_are_static_on_the_display_item() -> None:
    settings, inputs = _entity(unit="°C", label="Outside")
    item = display_items(settings, LAYOUT)[0]
    assert (item["label"], item["unit"]) == ("Outside", "°C")
    assert _value(settings, inputs) == "21.486"


def _source(source: str, fontsize: int = 3, **options) -> DeviceSettings:
    return _with_widgets({**_widget("w", source, **options), "fontsize": fontsize})


@pytest.mark.parametrize(
    ("condition", "shown"),
    [("partlycloudy", "Partly cloudy"), ("clear-night", "Clear"), ("new-condition", "new-condition")],
)
def test_weather_condition_in_words(condition: str, shown: str) -> None:
    inputs = Inputs(states={"weather.home": EntityState(condition, {"temperature": 4})})
    assert _value(_source("weather", entity="weather.home"), inputs) == shown


@pytest.mark.parametrize("states", [{}, {"weather.home": EntityState("unavailable", {})}])
def test_weather_without_a_condition_shows_the_placeholder(states: dict) -> None:
    assert _value(_source("weather", entity="weather.home"), Inputs(states=states)) == PLACEHOLDER


TEMPLATE = "{{ states('sensor.a') }} / {{ states('sensor.b') }}"


def test_template_result_is_the_value() -> None:
    inputs = Inputs(templates={TEMPLATE: "3 / 4"})
    assert _value(_source("template", template=TEMPLATE), inputs) == "3 / 4"


def test_an_empty_template_result_stays_empty() -> None:
    assert _value(_source("template", template=TEMPLATE), Inputs(templates={TEMPLATE: ""})) == ""


def test_a_failing_template_shows_the_placeholder_and_the_rest_renders() -> None:
    settings = _with_widgets(_widget("t", "template", template=TEMPLATE), {**_widget("c", "clock"), "y": 50})
    inputs = Inputs(template_errors={TEMPLATE: "boom"})
    assert without_leds(render(settings, LAYOUT, TOPICS, NOW, inputs).desired) == {
        TOPICS.item_value_set("0"): PLACEHOLDER,
        TOPICS.item_value_set("1"): "07:05",
    }


def test_values_are_transliterated_for_the_font() -> None:
    inputs = Inputs(templates={TEMPLATE: "Łódź \u2013 21"})
    assert _value(_source("template", template=TEMPLATE), inputs) == "Lodz - 21"
    assert (
        _value(_source("template", fontsize=5, template=TEMPLATE), inputs) == " - 21"
    )  # the large font has no letters


def test_a_template_with_surrounding_whitespace_finds_its_result() -> None:
    inputs = Inputs(templates={TEMPLATE: "3 / 4"})
    assert _value(_source("template", template=f"  {TEMPLATE}\n"), inputs) == "3 / 4"


def test_weather_forecast_summary_for_the_next_12_hours() -> None:
    from custom_components.buttonplus.core.inputs import Forecast

    start = NOW.replace(minute=0, second=0)
    hours = tuple(
        {"datetime": (start + timedelta(hours=h)).isoformat(), "temperature": 10 + h % 3, "wind_speed": 15}
        for h in range(-1, 24)
    )
    inputs = Inputs(
        states={"weather.home": EntityState("cloudy", {})},
        forecasts={"weather.home": Forecast("hourly", hours)},
    )
    widget = _widget("0", "weather", entity="weather.home", show="forecast")
    result = render(_with_widgets(widget), LAYOUT, TOPICS, NOW, inputs)
    assert result.desired[TOPICS.item_value_set("0")] == "12° ↑15"
    assert result.next_wakeup == start + timedelta(hours=1)  # the current hour leaves the window


def test_a_forecast_without_data_shows_the_placeholder_and_no_wakeup() -> None:
    widget = _widget("0", "weather", entity="weather.home", show="forecast")
    result = render(_with_widgets(widget), LAYOUT, TOPICS, NOW)
    assert result.desired[TOPICS.item_value_set("0")] == PLACEHOLDER
    assert result.next_wakeup is None


@pytest.mark.parametrize(
    ("align", "expected"), [("left", "21.5"), ("center", " " * 20 + "21.5"), ("right", " " * 40 + "21.5")]
)
def test_centred_and_right_values_are_padded_with_spaces(align: str, expected: str) -> None:
    """The device draws text from the box's left edge, so spaces move it to the middle or the end."""
    widget = {
        **_widget("t", "entity", entity="sensor.t", unit="°C"),
        "width": 100,
        "fontsize": 2,
        "align": align,
    }
    inputs = Inputs(states={"sensor.t": EntityState("21.5", {})})
    assert (
        render(_with_widgets(widget), LAYOUT, TOPICS, NOW, inputs).desired[TOPICS.item_value_set("0")]
        == expected
    )


def test_a_labelled_value_is_not_padded() -> None:
    widget = {**_widget("t", "entity", entity="sensor.t", label="Kitchen"), "width": 100, "align": "center"}
    inputs = Inputs(states={"sensor.t": EntityState("21.5", {})})
    assert (
        render(_with_widgets(widget), LAYOUT, TOPICS, NOW, inputs).desired[TOPICS.item_value_set("0")]
        == "21.5"
    )
