"""Rendering is pure: settings + layout + `now` -> desired topics and the next time to render."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.render import render
from custom_components.buttonplus.core.settings import DeviceSettings, default_settings
from custom_components.buttonplus.core.topics import Topics
from tests.common import load_device_config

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
        "align": "center",
        "options": options,
    }


def test_default_clock_shows_hours_and_minutes() -> None:
    result = render(default_settings(), LAYOUT, TOPICS, NOW)
    assert result.desired == {TOPICS.item_value_set("0"): "07:05"}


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
    assert next_minute.desired == {TOPICS.item_value_set("0"): "07:06"}


def test_clock_format_option() -> None:
    settings = _with_widgets(_widget("date", "clock", format="%d.%m"))
    assert render(settings, LAYOUT, TOPICS, NOW).desired == {TOPICS.item_value_set("0"): "12.12"}


def test_clock_uses_its_display_item_slot() -> None:
    settings = _with_widgets(_widget("other", "entity"), _widget("clock", "clock"))
    assert render(settings, LAYOUT, TOPICS, NOW).desired == {TOPICS.item_value_set("1"): "07:05"}


def test_without_a_clock_there_is_no_wakeup() -> None:
    result = render(_with_widgets(_widget("other", "entity")), LAYOUT, TOPICS, NOW)
    assert result.desired == {}
    assert result.next_wakeup is None


def test_no_display_no_output() -> None:
    no_display = parse_layout({"connectors": [{"connector": 1, "type": 1}]})
    result = render(default_settings(), no_display, TOPICS, NOW)
    assert result.desired == {}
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
    assert result.desired == {TOPICS.item_value_set("0"): "01:30"}
