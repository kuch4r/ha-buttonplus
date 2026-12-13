"""Default-schema MQTT topics and payloads of firmware 3.1.9-V2, as seen in the probe captures.

The only module that knows topic strings or payload formats. No Home Assistant imports.
"""

from __future__ import annotations

import json
import re
from enum import StrEnum

PREFIX = "buttonplus"
LED_SIDES = ("front", "wall")
_COLOR_STATE = re.compile(r"(\d{1,3}),(\d{1,3}),(\d{1,3})")


class Press(StrEnum):
    """`event_type` values on `.../pushbutton`. Short: click, release, shortpress.
    Long: click, longpress repeated (first after about 0.9 s, then about every 20 ms), release."""

    CLICK = "click"
    RELEASE = "release"
    SHORT = "shortpress"
    LONG = "longpress"


def button_id(position: int, page: int) -> str:
    """The device's `buttonid` for a physical position on a page, e.g. `6-1`."""
    return f"{position}-{page}"


class Topics:
    """Topics of one device; `device_id` is `core.deviceid`, not the macid."""

    def __init__(self, device_id: str) -> None:
        if not device_id or any(c in device_id for c in "/+#\x00"):
            raise ValueError(f"{device_id!r} cannot be used in an MQTT topic")
        self.base = f"{PREFIX}/{device_id}"
        self.page_set = f"{self.base}/page/set"
        self.page_state = f"{self.base}/page/state"
        self.brightness_set = f"{self.base}/brightness/set"
        self.brightness_state = f"{self.base}/brightness/state"
        self.subscriptions = (
            f"{self.base}/button/+/pushbutton",
            self.page_state,
            self.brightness_state,
            f"{self.base}/sensor/+",
        )

    def sensor(self, sensor_id: str) -> str:
        return f"{self.base}/sensor/{sensor_id}"

    def pushbutton(self, button: str) -> str:
        return f"{self.base}/button/{button}/pushbutton"

    def button_label_set(self, button: str) -> str:
        return f"{self.base}/button/{button}/label/set"

    def button_toplabel_set(self, button: str) -> str:
        return f"{self.base}/button/{button}/toplabel/set"

    def led_rgb_set(self, button: str, side: str) -> str:
        if side not in LED_SIDES:
            raise ValueError(f"LED side must be one of {LED_SIDES}, got {side!r}")
        return f"{self.base}/button/{button}/led/{side}/rgb/set"

    def led_on_set(self, button: str, side: str) -> str:
        """`1` or `0`; a colour alone leaves an LED that is off dark."""
        if side not in LED_SIDES:
            raise ValueError(f"LED side must be one of {LED_SIDES}, got {side!r}")
        return f"{self.base}/button/{button}/led/{side}/on/set"

    def item_value_set(self, item: str) -> str:
        return f"{self.base}/displayitem/{item}/value/set"

    def item_label_set(self, item: str) -> str:
        return f"{self.base}/displayitem/{item}/label/set"

    def item_unit_set(self, item: str) -> str:
        return f"{self.base}/displayitem/{item}/unit/set"

    def button_of(self, topic: str) -> str | None:
        """The buttonid of a `.../button/<id>/pushbutton` topic of this device, else None."""
        head, sep, rest = topic.partition(f"{self.base}/button/")
        if head or not sep:
            return None
        button, _, tail = rest.partition("/")
        return button if tail == "pushbutton" and button else None


def color_payload(color: int) -> str:
    """LED colour command: `#RRGGBB` (the device echoes it as `r,g,b`)."""
    return f"#{color:06X}"


def parse_color_state(payload: str) -> int | None:
    match = _COLOR_STATE.fullmatch(payload.strip())
    if not match:
        return None
    red, green, blue = (int(part) for part in match.groups())
    if max(red, green, blue) > 255:
        return None
    return red << 16 | green << 8 | blue


def parse_press(payload: str) -> Press | None:
    """The press event of a pushbutton payload, or None for anything unrecognised."""
    try:
        data = json.loads(payload)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    try:
        return Press(data.get("event_type"))
    except ValueError:
        return None
