"""The compiler replaces owned sections and keeps everything else of the device config."""

import copy

import pytest

from custom_components.buttonplus.core.broker import OWNED_BROKER_ID, broker_warnings
from custom_components.buttonplus.core.compiler import OWNED_SECTIONS, compile_config
from custom_components.buttonplus.core.layout import parse_layout
from custom_components.buttonplus.core.settings import default_settings
from tests.common import load_device_config

BROKER = {"host": "192.0.2.62", "port": 1883, "username": "buttonplus", "password": "pw"}


def _compile(device_config: dict, broker: dict = BROKER) -> dict:
    return compile_config(default_settings(), parse_layout(device_config["info"]), device_config, broker)


def _owned(compiled: dict) -> dict:
    (owned,) = [b for b in compiled["brokers"] if b["brokerid"] == OWNED_BROKER_ID]
    return owned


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
    for section in ("core", "sensors"):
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


def test_broker_to_the_same_host_and_port_becomes_the_owned_broker() -> None:
    device_config = load_device_config("reference_3.1.9-V2")
    device_config["brokers"][0]["futurefield"] = 7
    compiled = _compile(device_config)
    assert compiled["brokers"] == [
        {
            "brokerid": OWNED_BROKER_ID,
            "url": "mqtt://192.0.2.62/",
            "port": 1883,
            "wsport": 1884,
            "username": "buttonplus",
            "password": "pw",
            "defaultschema": True,
            "defaultschemalocalstate": True,
            "hassdiscovery": False,
            "futurefield": 7,
        }
    ]


def test_owned_broker_is_added_and_other_brokers_are_kept_without_discovery() -> None:
    device_config = load_device_config("reference_3.1.9-V2")
    compiled = _compile(device_config, {**BROKER, "host": "broker.lan", "port": 8883})
    other, owned = compiled["brokers"]
    assert other == {**device_config["brokers"][0], "hassdiscovery": False}
    assert owned["url"] == "mqtt://broker.lan/"
    assert owned["port"] == 8883
    assert owned["hassdiscovery"] is False
    assert owned["defaultschema"] is True


def test_recompiling_updates_the_owned_broker_instead_of_adding_one() -> None:
    device_config = load_device_config("reference_3.1.9-V2")
    once = _compile(device_config, {**BROKER, "host": "broker.lan"})
    twice = _compile({**once, "info": device_config["info"]}, {**BROKER, "host": "broker2.lan"})
    assert [b["brokerid"] for b in twice["brokers"]] == ["home_assistant", OWNED_BROKER_ID]
    assert _owned(twice)["url"] == "mqtt://broker2.lan/"


def test_ipv6_broker_url_uses_brackets() -> None:
    compiled = _compile(load_device_config("reference_3.1.9-V2"), {**BROKER, "host": "fd00::62"})
    assert _owned(compiled)["url"] == "mqtt://[fd00::62]/"


@pytest.mark.parametrize(
    ("url", "warned"),
    [("mqtt://mqtt.button.plus/", True), ("mqtts://button.plus", True), ("mqtt://192.0.2.5/", False)],
)
def test_public_button_plus_broker_is_warned_about(url: str, warned: bool) -> None:
    device_config = load_device_config("reference_3.1.9-V2")
    device_config["brokers"].append({**device_config["brokers"][0], "brokerid": "public", "url": url})
    compiled = _compile(device_config)
    assert broker_warnings(compiled) == (["public_broker"] if warned else [])


def test_mixed_case_host_takes_over_the_existing_broker() -> None:
    device_config = load_device_config("reference_3.1.9-V2")
    device_config["brokers"][0]["url"] = "mqtt://broker.lan/"
    compiled = _compile(device_config, {**BROKER, "host": "Broker.LAN"})
    assert [b["brokerid"] for b in compiled["brokers"]] == [OWNED_BROKER_ID]
    assert _owned(compiled)["url"] == "mqtt://broker.lan/"
