"""User settings of one device as plain data. No Home Assistant imports."""

from __future__ import annotations

import math
import re
import sys
from dataclasses import dataclass, field
from typing import Any

from .brightness import Brightness
from .errors import SettingsError
from .topics import LED_SIDES

__all__ = ["Brightness", "SettingsError"]

WIDGET_SOURCES = ("clock", "entity", "weather", "template", "notification")
WEATHER_SHOWS = ("condition", "forecast")  # forecast: max temperature, rain, wind over the next 12 h
_ENTITY_ID = re.compile(r"(?!.+__)(?!_)[\da-z_]+(?<!_)\.(?!_)[\da-z_]+(?<!_)")
_HEX_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
RULE_ONLY = ("update", "notification")  # any update entity has an update; any persistent notification
CLEARING = ("auto", "press")
PRESS_ACTIONS = ("none", "toggle", "run", "page")
RUNNABLE = ("script", "scene")
CONDITIONS = ("on", "equals", "above", "below", "template")
ALIGNMENTS = ("left", "center", "right")


@dataclass(frozen=True)
class Widget:
    """One item on the free-layout Home page; position and width in percent of the screen."""

    id: str
    source: str
    x: int
    y: int
    width: int
    fontsize: int
    align: str
    options: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Widget:
        try:
            widget = cls(
                id=_str(data["id"]),
                source=_choice(data["source"], WIDGET_SOURCES),
                x=_int(data["x"], 0, 100),
                y=_int(data["y"], 0, 100),
                width=_int(data["width"], 1, 100),
                fontsize=_int(data["fontsize"], 1, 10),
                align=_choice(data["align"], ALIGNMENTS),
                options=_dict(data.get("options", {})),
            )
        except (KeyError, TypeError) as err:
            raise SettingsError(f"Malformed widget: {err!r}") from err
        if "format" in widget.options:
            _str(widget.options["format"])
        for key in ("label", "unit", "entity", "attribute", "template"):
            if not isinstance(widget.options.get(key, ""), str):
                raise SettingsError(f"Widget {key} must be text, got {widget.options[key]!r}")
        if widget.options.get("round") is not None:
            _int(widget.options["round"], 0, sys.maxsize)
        if "show" in widget.options:
            _choice(widget.options["show"], WEATHER_SHOWS)
        return widget

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source": self.source,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "fontsize": self.fontsize,
            "align": self.align,
            "options": dict(self.options),
        }


@dataclass(frozen=True)
class Condition:
    """When an indicator is on: an entity's state (or `attribute`) is on, equals `value`,
    is above or below the number `value`, or a template renders true."""

    kind: str
    entity: str = ""
    attribute: str = ""
    value: str | float | None = None
    template: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any], kinds: tuple[str, ...] = CONDITIONS) -> Condition:
        data = _dict(data)
        kind = _choice(data.get("kind"), kinds)
        if kind in RULE_ONLY:
            return cls(kind)
        if kind == "template":
            return cls(kind, template=_str(data.get("template")))
        entity, attribute = _str(data.get("entity")), data.get("attribute", "")
        if not isinstance(attribute, str):
            raise SettingsError(f"Condition attribute must be text, got {attribute!r}")
        value = data.get("value")
        if kind == "equals" and not isinstance(value, str):
            raise SettingsError(f"Expected text to compare with, got {value!r}")
        if kind in ("above", "below") and not _is_number(value):
            raise SettingsError(f"Expected a number to compare with, got {value!r}")
        return cls(kind, entity, attribute, value if kind != "on" else None)

    def to_dict(self) -> dict[str, Any]:
        if self.kind in RULE_ONLY:
            return {"kind": self.kind}
        if self.kind == "template":
            return {"kind": self.kind, "template": self.template}
        data: dict[str, Any] = {"kind": self.kind, "entity": self.entity, "attribute": self.attribute}
        if self.kind != "on":
            data["value"] = self.value
        return data


@dataclass(frozen=True)
class PressAction:
    """What a press on an indicator button does: toggle `entity` (default: the condition's),
    run the script or scene `entity`, or jump to device page `page`."""

    kind: str = "none"
    entity: str = ""
    page: int = 0

    @classmethod
    def from_dict(cls, data: Any) -> PressAction:
        data = _dict(data)
        kind = _choice(data.get("kind"), PRESS_ACTIONS)
        if kind == "toggle":
            entity = data.get("entity", "")
            if entity != "":
                _entity_id(entity)
            return cls(kind, entity)
        if kind == "run":
            entity = _entity_id(data.get("entity"))
            if entity.split(".")[0] not in RUNNABLE:
                raise SettingsError(f"Expected a script or scene to run, got {entity!r}")
            return cls(kind, entity)
        if kind == "page":
            return cls(kind, page=_int(data.get("page"), 1, 99))
        return cls()

    def to_dict(self) -> dict[str, Any]:
        if self.kind == "page":
            return {"kind": self.kind, "page": self.page}
        if self.kind in ("toggle", "run"):
            return {"kind": self.kind, "entity": self.entity}
        return {"kind": self.kind}


@dataclass(frozen=True)
class Indicator:
    """Drives one button (by position) on Home from HA state: its LEDs, and optionally its label.

    `color` lights `sides` while the condition holds, `off_color` (None: dark) otherwise.
    The label is `label`, or the value of `label_entity` (or its `label_attribute`) when set.
    A click runs `action`.
    """

    button: int
    condition: Condition
    color: int = 0xFF8000
    sides: tuple[str, ...] = LED_SIDES
    off_color: int | None = None
    label: str = ""
    label_entity: str = ""
    label_attribute: str = ""
    action: PressAction = PressAction()

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Indicator:
        data = _dict(data)
        sides = _sides(data.get("sides", list(LED_SIDES)))
        texts = {key: data.get(key, "") for key in ("label", "label_entity", "label_attribute")}
        for key, text in texts.items():
            if not isinstance(text, str):
                raise SettingsError(f"Indicator {key} must be text, got {text!r}")
        off_color = data.get("off_color")
        return cls(
            button=_int(data.get("button"), 1, 64),
            condition=Condition.from_dict(data.get("condition")),
            color=_color(data.get("color", "#FF8000")),
            sides=sides,
            off_color=None if off_color is None else _color(off_color),
            **texts,
            action=PressAction.from_dict(data.get("action", {"kind": "none"})),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "button": self.button,
            "condition": self.condition.to_dict(),
            "color": _hex(self.color),
            "sides": list(self.sides),
            "off_color": None if self.off_color is None else _hex(self.off_color),
            "label": self.label,
            "label_entity": self.label_entity,
            "label_attribute": self.label_attribute,
            "action": self.action.to_dict(),
        }


@dataclass(frozen=True)
class HomeSettings:
    widgets: tuple[Widget, ...] = ()
    indicators: tuple[Indicator, ...] = ()

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HomeSettings:
        data = _dict(data)
        widgets = tuple(Widget.from_dict(w) for w in _list(data.get("widgets", [])))
        if len({w.id for w in widgets}) != len(widgets):
            raise SettingsError("Widget ids must be unique")
        indicators = tuple(Indicator.from_dict(i) for i in _list(data.get("indicators", [])))
        if len({i.button for i in indicators}) != len(indicators):
            raise SettingsError("A button can have only one indicator")
        return cls(widgets=widgets, indicators=indicators)

    def to_dict(self) -> dict[str, Any]:
        return {
            "widgets": [w.to_dict() for w in self.widgets],
            "indicators": [i.to_dict() for i in self.indicators],
        }


@dataclass(frozen=True)
class Navigation:
    """Button positions that page back and forward; both None = the two buttons beside the screen."""

    previous: int | None = None
    next: int | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Navigation:
        data = _dict(data)
        previous, following = data.get("previous"), data.get("next")
        if previous is None and following is None:
            return cls()
        nav = cls(previous=_int(previous, 1, 64), next=_int(following, 1, 64))
        if nav.previous == nav.next:
            raise SettingsError("Previous and next must be different buttons")
        return nav

    def to_dict(self) -> dict[str, Any]:
        return {"previous": self.previous, "next": self.next}


@dataclass(frozen=True)
class NotificationRule:
    """Lights `sides` of `buttons` (none: every button) in `color` while `trigger` holds.

    Rules are listed highest priority first; only the first active one is shown.
    `clear` is "auto" (when the trigger ends) or "press" (acknowledged by a press).
    """

    id: str
    trigger: Condition
    color: int = 0xFF0000
    sides: tuple[str, ...] = ("wall",)
    buttons: tuple[int, ...] = ()
    clear: str = "auto"
    text: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NotificationRule:
        data = _dict(data)
        text = data.get("text", "")
        if not isinstance(text, str):
            raise SettingsError(f"Notification text must be text, got {text!r}")
        buttons = tuple(_int(b, 1, 64) for b in _list(data.get("buttons", [])))
        if len(set(buttons)) != len(buttons):
            raise SettingsError(f"Notification buttons are listed twice: {buttons!r}")
        return cls(
            id=_str(data.get("id")),
            trigger=Condition.from_dict(data.get("trigger"), CONDITIONS + RULE_ONLY),
            color=_color(data.get("color", "#FF0000")),
            sides=_sides(data.get("sides", ["wall"])),
            buttons=buttons,
            clear=_choice(data.get("clear", "auto"), CLEARING),
            text=text,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "trigger": self.trigger.to_dict(),
            "color": _hex(self.color),
            "sides": list(self.sides),
            "buttons": list(self.buttons),
            "clear": self.clear,
            "text": self.text,
        }


@dataclass(frozen=True)
class General:
    inactivity_timeout: int = 30  # seconds without a press before returning Home; 0 = never
    brightness: Brightness = field(default_factory=Brightness)
    navigation: Navigation = field(default_factory=Navigation)
    notifications: tuple[NotificationRule, ...] = ()  # highest priority first

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> General:
        data = _dict(data)
        rules = tuple(NotificationRule.from_dict(r) for r in _list(data.get("notifications", [])))
        ids = [r.id for r in rules]
        if len(set(ids)) != len(ids):
            raise SettingsError(f"Notification rule ids must be unique, got {ids!r}")
        return cls(
            inactivity_timeout=_int(data.get("inactivity_timeout", 30), 0, 3600),
            brightness=Brightness.from_dict(_dict(data.get("brightness", {}))),
            navigation=Navigation.from_dict(data.get("navigation", {})),
            notifications=rules,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "inactivity_timeout": self.inactivity_timeout,
            "brightness": self.brightness.to_dict(),
            "navigation": self.navigation.to_dict(),
            "notifications": [r.to_dict() for r in self.notifications],
        }


@dataclass(frozen=True)
class DeviceSettings:
    general: General
    home: HomeSettings

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DeviceSettings:
        data = _dict(data)
        if "home" not in data:
            raise SettingsError("Settings have no Home page")
        return cls(
            general=General.from_dict(data.get("general", {})), home=HomeSettings.from_dict(data["home"])
        )

    def to_dict(self) -> dict[str, Any]:
        return {"general": self.general.to_dict(), "home": self.home.to_dict()}


def default_settings() -> DeviceSettings:
    """A new device: Home with a clock across the top, nothing else."""
    return DeviceSettings(
        general=General(),
        home=HomeSettings(
            widgets=(Widget(id="clock", source="clock", x=0, y=0, width=100, fontsize=5, align="center"),)
        ),
    )


def _str(value: Any) -> str:
    if not isinstance(value, str) or not value:
        raise SettingsError(f"Expected a non-empty string, got {value!r}")
    return value


def _int(value: Any, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise SettingsError(f"Expected an integer in {low}..{high}, got {value!r}")
    return value


def _sides(value: Any) -> tuple[str, ...]:
    sides = tuple(_choice(side, LED_SIDES) for side in _list(value))
    if not sides or len(set(sides)) != len(sides):
        raise SettingsError(f"Expected front and/or wall once each, got {sides!r}")
    return sides


def _entity_id(value: Any) -> str:
    """One entity id, as HA validates it: a service call would split "a.b, c.d" into two."""
    if not isinstance(value, str) or not _ENTITY_ID.fullmatch(value):
        raise SettingsError(f"Expected one entity id like script.goodnight, got {value!r}")
    return value


def _color(value: Any) -> int:
    if not isinstance(value, str) or not _HEX_COLOR.fullmatch(value):
        raise SettingsError(f"Expected a colour like #FF8000, got {value!r}")
    return int(value[1:], 16)


def _hex(color: int) -> str:
    return f"#{color:06X}"


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def _choice(value: Any, choices: tuple[str, ...]) -> str:
    if value not in choices:
        raise SettingsError(f"Expected one of {choices}, got {value!r}")
    return value


def _dict(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise SettingsError(f"Expected an object, got {type(value).__name__}")
    return value


def _list(value: Any) -> list[Any]:
    if not isinstance(value, list):
        raise SettingsError(f"Expected a list, got {type(value).__name__}")
    return value
