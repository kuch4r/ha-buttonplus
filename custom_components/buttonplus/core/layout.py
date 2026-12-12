"""Module layout of a Button+ device, read from `info.connectors` of `GET /config`."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Any

CONNECTORS = range(1, 5)


class ModuleType(IntEnum):
    """Connector type codes seen on firmware 3.x-V2. Other codes are refused until captured."""

    NONE = 0
    BAR = 1
    DISPLAY = 3


class LayoutError(ValueError):
    """`info.connectors` is missing or malformed."""


class UnknownModuleError(LayoutError):
    """A connector reports a module type this integration does not know yet."""

    def __init__(self, connector: int, type_code: int) -> None:
        super().__init__(
            f"Unknown module type {type_code} on connector {connector}. "
            "Please share the device's config export so this module can be supported."
        )
        self.connector = connector
        self.type_code = type_code


@dataclass(frozen=True)
class Module:
    connector: int
    type: ModuleType

    @property
    def buttons(self) -> tuple[int, ...]:
        """Each connector owns two button positions: 2n-1 (left) and 2n (right)."""
        if self.type is ModuleType.NONE:
            return ()
        return (2 * self.connector - 1, 2 * self.connector)


@dataclass(frozen=True)
class Layout:
    modules: tuple[Module, ...]

    @property
    def has_display(self) -> bool:
        return any(m.type is ModuleType.DISPLAY for m in self.modules)

    @property
    def display_buttons(self) -> tuple[int, ...]:
        return self._buttons_of(ModuleType.DISPLAY)

    @property
    def bar_buttons(self) -> tuple[int, ...]:
        return self._buttons_of(ModuleType.BAR)

    @property
    def buttons(self) -> tuple[int, ...]:
        return tuple(b for m in self.modules for b in m.buttons)

    def _buttons_of(self, module_type: ModuleType) -> tuple[int, ...]:
        return tuple(b for m in self.modules if m.type is module_type for b in m.buttons)


def parse_layout(info: dict[str, Any]) -> Layout:
    connectors = info.get("connectors")
    if not isinstance(connectors, list) or not connectors:
        raise LayoutError("Device reports no connectors")
    modules: dict[int, Module] = {}
    for entry in connectors:
        if not isinstance(entry, dict):
            raise LayoutError(f"Malformed connector entry: {entry}")
        connector, type_code = entry.get("connector"), entry.get("type")
        if connector not in CONNECTORS or not isinstance(type_code, int):
            raise LayoutError(f"Malformed connector entry: {entry}")
        if connector in modules:
            raise LayoutError(f"Connector {connector} reported twice")
        try:
            module_type = ModuleType(type_code)
        except ValueError:
            raise UnknownModuleError(connector, type_code) from None
        modules[connector] = Module(connector, module_type)
    return Layout(tuple(modules[c] for c in sorted(modules)))
