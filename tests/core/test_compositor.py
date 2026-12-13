"""The compositor picks one colour per physical LED and maps it onto the per-page button slots."""

import pytest

from custom_components.buttonplus.core.compiler import buttons
from custom_components.buttonplus.core.compositor import LedLayer, Priority, compose, led_payloads, led_slots
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.settings import default_settings
from custom_components.buttonplus.core.topics import Topics
from tests.common import load_device_config

RED, GREEN, BLUE, AMBER = 0xFF0000, 0x00FF00, 0x0000FF, 0xFFBF00
SLOTS = {(5, 1): "5-1", (5, 2): "5-2", (3, 0): "3-0"}


def _layer(color: int, priority: Priority, page: int | None = 1, position: int = 5, side: str = "front"):
    return LedLayer(position=position, side=side, color=color, priority=priority, page=page)


def test_unlit_leds_are_off() -> None:
    assert compose([], SLOTS) == {
        ("5-1", "front"): 0,
        ("5-1", "wall"): 0,
        ("5-2", "front"): 0,
        ("5-2", "wall"): 0,
        ("3-0", "front"): 0,
        ("3-0", "wall"): 0,
    }


@pytest.mark.parametrize(
    ("layers", "winner"),
    [
        ([(RED, Priority.FEATURE), (GREEN, Priority.INDICATOR)], GREEN),
        ([(GREEN, Priority.INDICATOR), (RED, Priority.FEATURE)], GREEN),
        ([(RED, Priority.FEATURE), (GREEN, Priority.INDICATOR), (BLUE, Priority.NOTIFICATION)], BLUE),
        ([(BLUE, Priority.NOTIFICATION), (0, Priority.NIGHT_OFF)], 0),
    ],
)
def test_the_highest_layer_wins(layers, winner) -> None:
    composed = compose([_layer(color, priority) for color, priority in layers], SLOTS)
    assert composed[("5-1", "front")] == winner
    assert composed[("5-1", "wall")] == 0


def test_on_a_tie_the_first_layer_wins() -> None:
    composed = compose([_layer(RED, Priority.INDICATOR), _layer(GREEN, Priority.INDICATOR)], SLOTS)
    assert composed[("5-1", "front")] == RED


def test_a_page_layer_lights_only_its_page() -> None:
    composed = compose([_layer(AMBER, Priority.FEATURE, page=2)], SLOTS)
    assert (composed[("5-1", "front")], composed[("5-2", "front")]) == (0, AMBER)


def test_a_layer_for_every_page_lights_every_slot_of_its_position() -> None:
    layers = [_layer(BLUE, Priority.NOTIFICATION, page=None, side="wall")]
    layers.append(_layer(BLUE, Priority.NOTIFICATION, page=None, position=3, side="wall"))
    composed = compose(layers, SLOTS)
    assert [composed[(b, "wall")] for b in ("5-1", "5-2", "3-0")] == [BLUE, BLUE, BLUE]


def test_a_page_layer_does_not_light_a_slot_shown_on_every_page() -> None:
    composed = compose([_layer(AMBER, Priority.FEATURE, page=1, position=3)], SLOTS)
    assert composed[("3-0", "front")] == 0


def test_layers_without_a_slot_are_dropped() -> None:
    composed = compose([_layer(RED, Priority.FEATURE, position=7)], SLOTS)
    assert set(composed.values()) == {0}


def test_led_slots_come_from_the_compiled_buttons() -> None:
    layout = parse_layout(load_device_config("reference_3.1.9-V2")["info"])
    assert led_slots(buttons(default_settings(), layout)) == {(3, 0): "3-0", (4, 0): "4-0"}


def test_led_payloads_set_the_colour_and_turn_the_led_on_or_off() -> None:
    topics = Topics("btn_kitchen")
    assert led_payloads({("5-1", "front"): AMBER, ("5-1", "wall"): 0}, topics) == {
        "buttonplus/btn_kitchen/button/5-1/led/front/rgb/set": "#FFBF00",
        "buttonplus/btn_kitchen/button/5-1/led/front/on/set": "1",
        "buttonplus/btn_kitchen/button/5-1/led/wall/rgb/set": "#000000",
        "buttonplus/btn_kitchen/button/5-1/led/wall/on/set": "0",
    }
