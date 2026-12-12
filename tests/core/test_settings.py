"""Settings are plain data: defaults, dict round trip, refusal of malformed input."""

import json
from pathlib import Path

import pytest

from custom_components.buttonplus.core.settings import (
    DeviceSettings,
    Navigation,
    SettingsError,
    Widget,
    default_settings,
)


def test_default_is_home_with_a_full_width_clock() -> None:
    settings = default_settings()
    assert settings.general.inactivity_timeout == 30
    assert settings.home.widgets == (
        Widget(id="clock", source="clock", x=0, y=0, width=100, fontsize=5, align="center"),
    )


def test_round_trip_through_dict() -> None:
    settings = DeviceSettings.from_dict(default_settings().to_dict())
    assert settings == default_settings()


def test_round_trip_keeps_widget_options() -> None:
    data = default_settings().to_dict()
    data["home"]["widgets"].append(
        {
            "id": "temp",
            "source": "entity",
            "x": 0,
            "y": 50,
            "width": 50,
            "fontsize": 3,
            "align": "left",
            "options": {"entity_id": "sensor.kitchen", "unit": "°C"},
        }
    )
    settings = DeviceSettings.from_dict(data)
    assert settings.home.widgets[1].options == {"entity_id": "sensor.kitchen", "unit": "°C"}
    assert DeviceSettings.from_dict(settings.to_dict()) == settings


def test_navigation_defaults_to_the_display_buttons_and_round_trips() -> None:
    assert default_settings().general.navigation == Navigation()
    data = default_settings().to_dict()
    assert data["general"]["navigation"] == {"previous": None, "next": None}
    data["general"]["navigation"] = {"previous": 5, "next": 6}
    settings = DeviceSettings.from_dict(data)
    assert settings.general.navigation == Navigation(previous=5, next=6)
    assert DeviceSettings.from_dict(settings.to_dict()) == settings


def test_settings_saved_before_navigation_existed_load() -> None:
    data = default_settings().to_dict()
    del data["general"]["navigation"]
    assert DeviceSettings.from_dict(data) == default_settings()


def test_to_dict_is_json_ready() -> None:
    data = default_settings().to_dict()
    assert data["home"]["widgets"][0]["options"] == {}
    assert isinstance(data["home"]["widgets"], list)


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.pop("home"),
        lambda d: d["general"].update(inactivity_timeout=-1),
        lambda d: d["general"].update(navigation={"previous": 5, "next": 5}),
        lambda d: d["general"].update(navigation={"previous": 5}),
        lambda d: d["general"].update(navigation={"previous": 0, "next": 1}),
        lambda d: d["general"].update(navigation={"previous": True, "next": 2}),
        lambda d: d["general"].update(navigation=[5, 6]),
        lambda d: d["home"]["widgets"][0].update(source="radio"),
        lambda d: d["home"]["widgets"][0].update(width=0),
        lambda d: d["home"]["widgets"][0].update(x=101),
        lambda d: d["home"]["widgets"][0].update(align="justify"),
        lambda d: d["home"].update(widgets=[d["home"]["widgets"][0]] * 2),
        lambda d: d["home"]["widgets"][0].update(options=[]),
    ],
)
def test_malformed_settings_are_refused(change) -> None:
    data = default_settings().to_dict()
    change(data)
    with pytest.raises(SettingsError):
        DeviceSettings.from_dict(data)


def test_default_brightness_follows_the_onboard_light_sensor() -> None:
    brightness = default_settings().general.brightness
    assert brightness.mode == "lux"
    assert brightness.sensor is None


def test_settings_without_brightness_get_the_default() -> None:
    """Settings stored before brightness existed."""
    data = default_settings().to_dict()
    del data["general"]["brightness"]
    assert DeviceSettings.from_dict(data) == default_settings()


def test_a_clock_format_must_be_text() -> None:
    data = default_settings().to_dict()
    data["home"]["widgets"][0]["options"] = {"format": 5}
    with pytest.raises(SettingsError):
        DeviceSettings.from_dict(data)


def test_frontend_fixture_is_the_default_settings() -> None:
    """The panel's tests edit this draft; keep it in step with the core."""
    fixture = Path(__file__).parents[1] / "fixtures" / "settings" / "default.json"
    assert json.loads(fixture.read_text(encoding="utf-8")) == default_settings().to_dict()
