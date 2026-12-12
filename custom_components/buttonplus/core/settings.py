"""User settings of one device as plain data. No Home Assistant imports."""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass, field
from typing import Any

from .brightness import Brightness
from .errors import SettingsError

__all__ = ["Brightness", "SettingsError"]

WIDGET_SOURCES = ("clock", "entity", "weather", "template")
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
    def from_dict(cls, data: dict[str, Any]) -> Condition:
        data = _dict(data)
        kind = _choice(data.get("kind"), CONDITIONS)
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
        if self.kind == "template":
            return {"kind": self.kind, "template": self.template}
        data: dict[str, Any] = {"kind": self.kind, "entity": self.entity, "attribute": self.attribute}
        if self.kind != "on":
            data["value"] = self.value
        return data


@dataclass(frozen=True)
class Indicator:
    """Drives one button (by position) from HA state."""

    button: int
    condition: Condition

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Indicator:
        data = _dict(data)
        return cls(
            button=_int(data.get("button"), 1, 64), condition=Condition.from_dict(data.get("condition"))
        )

    def to_dict(self) -> dict[str, Any]:
        return {"button": self.button, "condition": self.condition.to_dict()}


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
class General:
    inactivity_timeout: int = 30  # seconds without a press before returning Home; 0 = never
    brightness: Brightness = field(default_factory=Brightness)
    navigation: Navigation = field(default_factory=Navigation)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> General:
        data = _dict(data)
        return cls(
            inactivity_timeout=_int(data.get("inactivity_timeout", 30), 0, 3600),
            brightness=Brightness.from_dict(_dict(data.get("brightness", {}))),
            navigation=Navigation.from_dict(data.get("navigation", {})),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "inactivity_timeout": self.inactivity_timeout,
            "brightness": self.brightness.to_dict(),
            "navigation": self.navigation.to_dict(),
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
