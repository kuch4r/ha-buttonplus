"""Preview page model: the compiled items and buttons, with the values HA would publish."""

import json
from datetime import UTC, datetime
from pathlib import Path

from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.preview import page_model
from custom_components.buttonplus.core.settings import default_settings
from tests.common import load_device_config

NOW = datetime(2026, 12, 12, 7, 5, 42, tzinfo=UTC)
REFERENCE = parse_layout({"connectors": [{"connector": i, "type": t} for i, t in enumerate([0, 3, 1, 1], 1)]})
BARS_ONLY = parse_layout({"connectors": [{"connector": i, "type": t} for i, t in enumerate([0, 1, 1], 1)]})


def test_home_items_carry_their_live_value() -> None:
    model, wakeup = page_model(default_settings(), REFERENCE, NOW)
    assert wakeup == datetime(2026, 12, 12, 7, 6, tzinfo=UTC)
    assert model["connectors"] == [0, 3, 1, 1]
    assert model["items"] == [
        {
            "displayitemid": "0",
            "page": 1,
            "x": 0,
            "y": 0,
            "width": 100,
            "fontsize": 5,
            "align": "center",
            "slot": "home/clock",
            "label": "",
            "unit": "",
            "value": "07:05",
        }
    ]


def test_navigation_buttons_are_on_every_page() -> None:
    buttons = page_model(default_settings(), REFERENCE, NOW)[0]["buttons"]
    assert [(b["buttonid"], b["position"], b["page"]) for b in buttons] == [("3-0", 3, 0), ("4-0", 4, 0)]
    assert all(b["svg"].startswith("<svg") for b in buttons)


def test_a_layout_without_display_has_no_items() -> None:
    model, _wakeup = page_model(default_settings(), BARS_ONLY, NOW)
    assert model["items"] == []
    assert model["buttons"] == []


def test_frontend_fixture_matches_the_reference_model() -> None:
    """The panel's preview tests render this captured layout; keep it in step with the core."""
    fixture = Path(__file__).parents[1] / "fixtures" / "preview" / "reference_3.1.9-V2.json"
    layout = parse_layout(load_device_config("reference_3.1.9-V2")["info"])
    model, _ = page_model(default_settings(), layout, NOW)
    assert json.loads(fixture.read_text(encoding="utf-8")) == model
