"""The compiler replaces owned sections and keeps everything else of the device config."""

import copy

from custom_components.buttonplus.core.compiler import OWNED_SECTIONS, compile_config
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.settings import default_settings
from tests.common import load_device_config


def _compile(device_config: dict) -> dict:
    return compile_config(default_settings(), parse_layout(device_config["info"]), device_config)


def test_output_is_a_configsave_body_without_info() -> None:
    assert "info" not in _compile(load_device_config("reference_3.1.9-V2"))


def test_owned_sections_are_replaced() -> None:
    compiled = _compile(load_device_config("reference_3.1.9-V2"))
    assert set(OWNED_SECTIONS) <= set(compiled)
    original = load_device_config("reference_3.1.9-V2")
    assert all(compiled[s] != original[s] for s in OWNED_SECTIONS if original[s])


def test_unowned_sections_are_kept_as_they_are() -> None:
    original = load_device_config("reference_3.1.9-V2")
    compiled = _compile(original)
    for section in ("core", "brokers", "sensors"):
        assert compiled[section] == original[section]


def test_unknown_fields_survive() -> None:
    device_config = load_device_config("reference_3.1.9-V2")
    device_config["futuresection"] = {"a": 1}
    device_config["core"]["futurefield"] = [1, 2]
    compiled = _compile(device_config)
    assert compiled["futuresection"] == {"a": 1}
    assert compiled["core"]["futurefield"] == [1, 2]


def test_device_config_is_not_modified() -> None:
    device_config = load_device_config("reference_3.1.9-V2")
    before = copy.deepcopy(device_config)
    compiled = _compile(device_config)
    compiled["core"]["location"] = "changed"
    assert device_config == before


def test_compiling_is_deterministic_and_idempotent() -> None:
    device_config = load_device_config("reference_3.1.9-V2")
    once = _compile(device_config)
    twice = _compile({**once, "info": device_config["info"]})
    assert once == twice
