"""Module layout is derived from info.connectors, never assumed."""

import ast
from pathlib import Path

import pytest

from custom_components.buttonplus.core.layout import (
    LayoutError,
    ModuleType,
    UnknownModuleError,
    parse_layout,
)
from tests.common import load_device_config

CORE = Path(__file__).parents[2] / "custom_components" / "buttonplus" / "core"


def _info(*types: int) -> dict:
    return {"connectors": [{"id": i, "connector": i + 1, "type": t} for i, t in enumerate(types)]}


def test_reference_device() -> None:
    layout = parse_layout(load_device_config("reference_3.1.9-V2")["info"])
    assert [m.type for m in layout.modules] == [
        ModuleType.NONE,
        ModuleType.DISPLAY,
        ModuleType.BAR,
        ModuleType.BAR,
    ]
    assert layout.has_display
    assert layout.display_buttons == (3, 4)
    assert layout.bar_buttons == (5, 6, 7, 8)
    assert layout.buttons == (3, 4, 5, 6, 7, 8)


def test_buttons_follow_connector_position() -> None:
    layout = parse_layout(_info(1, 0, 3, 1))
    assert layout.display_buttons == (5, 6)
    assert layout.bar_buttons == (1, 2, 7, 8)


def test_no_display_module() -> None:
    layout = parse_layout(_info(1, 1, 0, 0))
    assert not layout.has_display
    assert layout.display_buttons == ()
    assert layout.buttons == (1, 2, 3, 4)


def test_connector_order_in_json_does_not_matter() -> None:
    info = _info(0, 3, 1, 1)
    info["connectors"].reverse()
    assert parse_layout(info) == parse_layout(_info(0, 3, 1, 1))


def test_unknown_module_type_is_refused_with_details() -> None:
    with pytest.raises(UnknownModuleError) as err:
        parse_layout(_info(0, 3, 7, 1))
    assert err.value.connector == 3
    assert err.value.type_code == 7
    assert "connector 3" in str(err.value)


@pytest.mark.parametrize(
    "info",
    [
        {},
        {"connectors": []},
        {"connectors": 5},
        {"connectors": [None]},
        {"connectors": [{"connector": 1}]},
        {"connectors": [{"connector": 5, "type": 1}]},
        {"connectors": [{"connector": 1, "type": 1}, {"connector": 1, "type": 3}]},
    ],
    ids=["missing", "empty", "not-a-list", "null-entry", "no-type", "out-of-range", "duplicate"],
)
def test_malformed_connectors(info: dict) -> None:
    with pytest.raises(LayoutError):
        parse_layout(info)


def test_core_has_no_home_assistant_imports() -> None:
    for path in CORE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            assert not any(n.split(".")[0] == "homeassistant" for n in names), path.name
