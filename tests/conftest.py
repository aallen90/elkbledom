"""Shared fixtures for the ElkBLEDOM integration tests.

Uses pytest-homeassistant-custom-component, which provides a real Home
Assistant test instance. Bluetooth I/O is mocked, so no hardware is needed.
"""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import AsyncMock, patch

import pytest
from bleak.backends.device import BLEDevice
from homeassistant.const import CONF_MAC
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.elkbledom.const import DOMAIN

pytest_plugins = "pytest_homeassistant_custom_component"

TEST_MAC = "AA:BB:CC:DD:EE:FF"
TEST_NAME = "ELK-BLEDOM Test"


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Allow HA to load the custom_components/elkbledom package."""


@pytest.fixture
def ble_device() -> BLEDevice:
    return BLEDevice(TEST_MAC, "ELK-BLEDOM", details={})


@pytest.fixture
def mock_write() -> Generator[AsyncMock]:
    """Capture every GATT write the integration would send."""
    with patch(
        "custom_components.elkbledom.device.BLEDOMInstance._write",
        new_callable=AsyncMock,
    ) as write:
        yield write


@pytest.fixture
def mock_bluetooth(ble_device: BLEDevice) -> Generator[None]:
    """Replace BLE discovery and connection with in-memory stubs."""
    with (
        patch(
            "custom_components.elkbledom.device.async_ble_device_from_address",
            return_value=ble_device,
        ),
        patch(
            "custom_components.elkbledom.device.async_discovered_service_info",
            return_value=[],
        ),
        patch(
            "custom_components.elkbledom.device.BLEDOMInstance.update",
            new_callable=AsyncMock,
        ),
    ):
        yield


@pytest.fixture
async def setup_integration(hass, mock_bluetooth, mock_write):
    """Set up a configured ElkBLEDOM entry and return it."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=TEST_NAME,
        data={CONF_MAC: TEST_MAC, "name": TEST_NAME},
        unique_id=TEST_MAC,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    yield entry
