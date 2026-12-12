"""Drift: does the device still hold what we pushed? Only fields the integration sets count."""

import copy

import pytest

from custom_components.buttonplus.core.broker import OWNED_BROKER_ID
from custom_components.buttonplus.core.compiler import compile_config
from custom_components.buttonplus.core.drift import config_drift, owned_drift
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.settings import default_settings
from tests.common import load_device_config

BROKER = {"host": "192.0.2.62", "port": 1883, "username": "buttonplus", "password": "REDACTED"}
REFERENCE = load_device_config("reference_3.1.9-V2")
EXPECTED = compile_config(default_settings(), parse_layout(REFERENCE["info"]), REFERENCE, BROKER)


def _read_back() -> dict:
    """What GET /config would return right after pushing EXPECTED."""
    return {"info": copy.deepcopy(REFERENCE["info"]), **copy.deepcopy(EXPECTED)}


def _owned(config: dict) -> dict:
    (owned,) = [b for b in config["brokers"] if b["brokerid"] == OWNED_BROKER_ID]
    return owned


def test_identical_read_back_has_no_drift() -> None:
    assert owned_drift(EXPECTED, _read_back()) == []


def test_firmware_added_defaults_do_not_count() -> None:
    actual = _read_back()
    actual["displayitems"][0]["newfield"] = 7
    _owned(actual)["keepalive"] = 60
    actual["newsection"] = {"x": 1}
    assert owned_drift(EXPECTED, actual) == []


def test_unowned_changes_do_not_count() -> None:
    actual = _read_back()
    actual["core"]["location"] = "Hall"
    actual["sensors"] = []
    assert owned_drift(EXPECTED, actual) == []


@pytest.mark.parametrize(
    ("change", "path"),
    [
        (lambda c: c["displayitems"][0].update(fontsize=2), "displayitems/0/fontsize"),
        (lambda c: c["displayitems"].clear(), "displayitems/0"),
        (lambda c: c["displayitems"].append({"displayitemid": "9"}), "displayitems/9"),
        (lambda c: c["buttons"].append({"buttonid": "5-1"}), "buttons/5-1"),
        (lambda c: c.pop("displayitems"), "displayitems"),
        (lambda c: _owned(c).update(url="mqtt://192.0.2.1/"), f"brokers/{OWNED_BROKER_ID}/url"),
        (lambda c: c["brokers"].clear(), f"brokers/{OWNED_BROKER_ID}"),
    ],
)
def test_owned_changes_are_drift(change, path: str) -> None:
    actual = _read_back()
    change(actual)
    assert path in owned_drift(EXPECTED, actual)


def test_discovery_switched_back_on_any_broker_is_drift() -> None:
    expected = copy.deepcopy(EXPECTED)
    expected["brokers"].append({"brokerid": "other", "url": "mqtt://192.0.2.9/", "hassdiscovery": False})
    actual = {"info": REFERENCE["info"], **copy.deepcopy(expected)}
    actual["brokers"][1]["hassdiscovery"] = True
    assert owned_drift(expected, actual) == ["brokers/other/hassdiscovery"]


def test_other_broker_fields_do_not_count() -> None:
    expected = copy.deepcopy(EXPECTED)
    expected["brokers"].append({"brokerid": "other", "url": "mqtt://192.0.2.9/", "hassdiscovery": False})
    actual = {"info": REFERENCE["info"], **copy.deepcopy(expected)}
    actual["brokers"][1]["url"] = "mqtt://192.0.2.10/"
    assert owned_drift(expected, actual) == []


def test_config_drift_is_empty_when_the_device_has_the_settings() -> None:
    assert config_drift(default_settings(), parse_layout(REFERENCE["info"]), _read_back(), BROKER) == []


def test_config_drift_names_what_the_device_lost() -> None:
    assert config_drift(default_settings(), parse_layout(REFERENCE["info"]), REFERENCE, BROKER) != []
