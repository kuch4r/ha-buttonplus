"""The panel's starter layouts pass the backend's checks on the reference device."""

import json
from pathlib import Path

import pytest

from custom_components.buttonplus.core.compiler import validate
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.settings import DeviceSettings, HomeSettings, default_settings
from tests.common import load_device_config

STARTERS_FILE = Path(__file__).parents[2] / "frontend-src" / "starter-layouts.json"
STARTERS = json.loads(STARTERS_FILE.read_text("utf-8"))
LAYOUT = parse_layout(load_device_config("reference_3.1.9-V2")["info"])


@pytest.mark.parametrize("layout", STARTERS, ids=[s["id"] for s in STARTERS])
def test_a_starter_layout_validates_on_the_reference_device(layout: dict) -> None:
    home = HomeSettings.from_dict({"widgets": layout["widgets"]})
    assert validate(DeviceSettings(general=default_settings().general, home=home), LAYOUT) == []
