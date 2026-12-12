"""Shared fixtures."""

from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable loading custom_components in every test."""
    return


@pytest.fixture(autouse=True)
def _no_mqtt_misc_loop():
    """The MQTT mock's client misc-loop timer would outlive each test; it is not needed."""
    with patch("homeassistant.components.mqtt.client.MQTT._async_start_misc_periodic"):
        yield
