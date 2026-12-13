"""Home widgets become display items on page 1; limits are reported by validate()."""

import json

import pytest

from custom_components.buttonplus.core.compiler import (
    HOME_PAGE,
    MAX_DISPLAY_ITEMS,
    Problem,
    compile_config,
    slot_map,
    validate,
)
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.settings import DeviceSettings, Widget, default_settings
from tests.common import FIXTURES, load_device_config

BROKER = {"host": "192.0.2.62", "port": 1883, "username": "buttonplus", "password": "REDACTED"}
REFERENCE = load_device_config("reference_3.1.9-V2")
LAYOUT = parse_layout(REFERENCE["info"])
NO_DISPLAY = parse_layout({"connectors": [{"id": 0, "connector": 1, "type": 1}]})


def _with_widgets(*widgets: Widget) -> DeviceSettings:
    base = default_settings()
    return DeviceSettings(general=base.general, home=type(base.home)(widgets=widgets))


def _widget(wid: str, **changes) -> Widget:
    fields = {"id": wid, "source": "entity", "x": 0, "y": 50, "width": 50, "fontsize": 3, "align": "left"}
    return Widget(**{**fields, **changes})


def test_home_only_golden() -> None:
    compiled = compile_config(default_settings(), LAYOUT, REFERENCE, BROKER)
    golden = json.loads((FIXTURES / "golden" / "home_only.json").read_text(encoding="utf-8"))
    assert compiled == golden


def test_widget_fields_map_onto_a_display_item() -> None:
    widget = _widget("t", x=50, align="right", options={"label": "Kitchen", "unit": "°C", "round": 1})
    (item,) = compile_config(_with_widgets(widget), LAYOUT, REFERENCE, BROKER)["displayitems"]
    assert item == {
        "displayitemid": "0",
        "x": 50,
        "y": 50,
        "page": HOME_PAGE,
        "boxtype": 0,
        "fontsize": 3,
        "align": 0,
        "width": 50,
        "label": "Kitchen",
        "unit": "°C",
        "round": 1,
        "topics": [],
    }


def test_slot_map_names_the_display_item_of_each_widget() -> None:
    settings = _with_widgets(_widget("a"), _widget("b", x=50))
    assert slot_map(settings, LAYOUT) == {"home/a": "0", "home/b": "1"}


def test_valid_settings_have_no_problems() -> None:
    assert validate(default_settings(), LAYOUT) == []


def test_widget_past_the_right_edge_is_reported() -> None:
    assert validate(_with_widgets(_widget("w", x=60, width=50)), LAYOUT) == [
        Problem("widget_overflow", "home/w")
    ]


def test_too_many_display_items_are_reported_and_not_compiled() -> None:
    widgets = [
        _widget(f"w{i}", x=20 * (i // 10), y=10 * (i % 10), width=20, fontsize=1)
        for i in range(MAX_DISPLAY_ITEMS + 1)
    ]
    settings = _with_widgets(*widgets)
    assert validate(settings, LAYOUT) == [Problem("too_many_display_items", "home")]
    assert len(compile_config(settings, LAYOUT, REFERENCE, BROKER)["displayitems"]) == MAX_DISPLAY_ITEMS


@pytest.mark.parametrize("settings", [default_settings()])
def test_without_a_display_home_widgets_are_reported_and_not_compiled(settings) -> None:
    assert validate(settings, NO_DISPLAY) == [Problem("no_display", "home")]
    config = {
        **REFERENCE,
        "info": {**REFERENCE["info"], "connectors": [{"id": 0, "connector": 1, "type": 1}]},
    }
    assert compile_config(settings, NO_DISPLAY, config, BROKER)["displayitems"] == []
    assert slot_map(settings, NO_DISPLAY) == {}
