"""The reference device capture is usable as a fixture and holds no credentials."""

from .common import load_device_config

SECRET_KEYS = {"password", "username", "ssid", "wifipassword"}


def _secret_values(node, path=""):
    if isinstance(node, dict):
        for key, value in node.items():
            if key.lower() in SECRET_KEYS and value not in ("", "REDACTED"):
                yield f"{path}.{key}"
            yield from _secret_values(value, f"{path}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _secret_values(value, f"{path}[{index}]")


def test_reference_config_loads() -> None:
    config = load_device_config("reference_3.1.9-V2")
    assert config["info"]["firmware"] == "3.1.9-V2"
    assert set(config) == {"info", "core", "buttons", "displayitems", "brokers", "sensors"}


def test_reference_config_has_no_credentials() -> None:
    assert list(_secret_values(load_device_config("reference_3.1.9-V2"))) == []


def test_loader_returns_independent_copies() -> None:
    first = load_device_config("reference_3.1.9-V2")
    first["core"]["brightness"] = 0
    assert load_device_config("reference_3.1.9-V2")["core"]["brightness"] != 0
