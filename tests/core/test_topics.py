"""Topics and payloads are exactly what 3.1.9-V2 used in the probe captures."""

import pytest

from custom_components.buttonplus.core.topics import (
    Press,
    Topics,
    button_id,
    color_payload,
    parse_color_state,
    parse_press,
)

T = Topics("btn_kitchen")


def test_device_level_topics() -> None:
    assert T.page_set == "buttonplus/btn_kitchen/page/set"
    assert T.page_state == "buttonplus/btn_kitchen/page/state"
    assert T.brightness_set == "buttonplus/btn_kitchen/brightness/set"
    assert T.brightness_state == "buttonplus/btn_kitchen/brightness/state"
    assert T.sensor("sens1") == "buttonplus/btn_kitchen/sensor/sens1"


def test_button_topics() -> None:
    bid = button_id(position=6, page=1)
    assert bid == "6-1"
    assert T.pushbutton(bid) == "buttonplus/btn_kitchen/button/6-1/pushbutton"
    assert T.button_label_set(bid) == "buttonplus/btn_kitchen/button/6-1/label/set"
    assert T.button_toplabel_set(bid) == "buttonplus/btn_kitchen/button/6-1/toplabel/set"
    assert T.led_rgb_set(bid, "front") == "buttonplus/btn_kitchen/button/6-1/led/front/rgb/set"
    assert T.led_rgb_set(bid, "wall") == "buttonplus/btn_kitchen/button/6-1/led/wall/rgb/set"
    assert T.led_on_set(bid, "wall") == "buttonplus/btn_kitchen/button/6-1/led/wall/on/set"


def test_led_side_must_be_front_or_wall() -> None:
    with pytest.raises(ValueError):
        T.led_rgb_set("6-1", "back")


def test_display_item_topics() -> None:
    assert T.item_value_set("0") == "buttonplus/btn_kitchen/displayitem/0/value/set"
    assert T.item_label_set("0") == "buttonplus/btn_kitchen/displayitem/0/label/set"
    assert T.item_unit_set("0") == "buttonplus/btn_kitchen/displayitem/0/unit/set"


def test_subscriptions_cover_presses_page_brightness_and_sensors() -> None:
    assert T.subscriptions == (
        "buttonplus/btn_kitchen/button/+/pushbutton",
        "buttonplus/btn_kitchen/page/state",
        "buttonplus/btn_kitchen/brightness/state",
        "buttonplus/btn_kitchen/sensor/+",
    )


@pytest.mark.parametrize("device_id", ["", "a/b", "a+b", "a#", "a\x00"])
def test_device_id_unusable_in_a_topic_is_refused(device_id: str) -> None:
    with pytest.raises(ValueError):
        Topics(device_id)


@pytest.mark.parametrize(
    ("color", "payload"),
    [(0xFF0000, "#FF0000"), (0, "#000000"), (0xFFD35F, "#FFD35F")],
)
def test_color_payload_is_hash_hex(color: int, payload: str) -> None:
    assert color_payload(color) == payload


def test_color_state_is_comma_separated_decimal() -> None:
    assert parse_color_state("255,211,95") == 0xFFD35F
    assert parse_color_state("0,0,0") == 0
    assert parse_color_state("nonsense") is None
    assert parse_color_state("256,0,0") is None


@pytest.mark.parametrize(
    ("payload", "press"),
    [
        ('{"event_type": "click"}', Press.CLICK),
        ('{"event_type": "release"}', Press.RELEASE),
        ('{"event_type": "shortpress"}', Press.SHORT),
        ('{"event_type": "longpress"}', Press.LONG),
    ],
)
def test_press_payloads(payload: str, press: Press) -> None:
    assert parse_press(payload) is press


@pytest.mark.parametrize("payload", ["", "click", "[]", '{"event_type": "triple"}', '{"x": 1}'])
def test_unknown_press_payload_is_ignored(payload: str) -> None:
    assert parse_press(payload) is None


def test_button_id_of_a_pushbutton_topic() -> None:
    assert T.button_of("buttonplus/btn_kitchen/button/6-1/pushbutton") == "6-1"
    assert T.button_of("buttonplus/other/button/6-1/pushbutton") is None
    assert T.button_of("buttonplus/btn_kitchen/page/state") is None
