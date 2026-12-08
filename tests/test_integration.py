"""End-to-end checks of the ElkBLEDOM integration inside Home Assistant."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components import button, light
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID, SERVICE_TURN_ON
from homeassistant.core import HomeAssistant

from custom_components.elkbledom.const import DOMAIN
from custom_components.elkbledom.protocol import build_time_sync_cmd

SERVICE_PRESS = "press"


def _instance(hass: HomeAssistant, entry):
    return hass.data[DOMAIN][entry.entry_id]["instance"]


def _entity_id(hass: HomeAssistant, domain: str, suffix: str = "") -> str:
    matches = [s.entity_id for s in hass.states.async_all(domain) if s.entity_id.endswith(suffix)]
    assert matches, f"no {domain} entity ending with {suffix!r}"
    return matches[0]


async def test_setup_and_unload(hass: HomeAssistant, setup_integration, mock_write) -> None:
    """The entry loads, creates entities, and unloads cleanly."""
    entry = setup_integration
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.async_all(light.DOMAIN)
    assert hass.states.async_all(button.DOMAIN)

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_sync_time_button_sends_time_frame(hass: HomeAssistant, setup_integration, mock_write, freezer) -> None:
    """Pressing Sync Time writes the time frame (regression: used to raise TypeError)."""
    freezer.move_to("2026-12-07 13:05:09")
    now = datetime.now()
    mock_write.reset_mock()

    entity_id = _entity_id(hass, button.DOMAIN, "sync_time")
    await hass.services.async_call(button.DOMAIN, SERVICE_PRESS, {ATTR_ENTITY_ID: entity_id}, blocking=True)

    mock_write.assert_awaited_once()
    frame = list(mock_write.await_args.args[0])
    assert frame == build_time_sync_cmd(now.hour, now.minute, now.second, now.isoweekday())


async def test_custom_time_frame_layout(hass: HomeAssistant, setup_integration, mock_write) -> None:
    """custom_time encodes hour, minute, second and day exactly as given."""
    instance = _instance(hass, setup_integration)
    mock_write.reset_mock()

    await instance.custom_time(7, 30, 15, 2)

    mock_write.assert_awaited_once()
    assert list(mock_write.await_args.args[0]) == [0x7E, 0x07, 0x83, 7, 30, 15, 2, 0xFF, 0xEF]


async def test_light_color_temp_kelvin_turn_on(hass: HomeAssistant, setup_integration, mock_write) -> None:
    """Setting color temperature through HA reaches the device (regression: AttributeError)."""
    entity_id = _entity_id(hass, light.DOMAIN)
    mock_write.reset_mock()

    await hass.services.async_call(
        light.DOMAIN,
        SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: entity_id, light.ATTR_COLOR_TEMP_KELVIN: 4000},
        blocking=True,
    )

    assert mock_write.await_count >= 1
    state = hass.states.get(entity_id)
    assert state is not None and state.state == "on"


async def test_light_rgb_turn_on(hass: HomeAssistant, setup_integration, mock_write) -> None:
    """RGB color through HA produces a write and a 3-tuple rgb_color attribute."""
    entity_id = _entity_id(hass, light.DOMAIN)
    mock_write.reset_mock()

    await hass.services.async_call(
        light.DOMAIN,
        SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: entity_id, light.ATTR_RGB_COLOR: [255, 0, 0]},
        blocking=True,
    )

    assert mock_write.await_count >= 1
    rgb = hass.states.get(entity_id).attributes.get(light.ATTR_RGB_COLOR)
    assert rgb is not None and len(rgb) == 3


async def test_setup_does_not_wait_for_ble_connection(hass: HomeAssistant, mock_bluetooth, mock_write) -> None:
    """Setup completes even if the strip never answers (regression: blocked HA startup)."""
    import asyncio
    from unittest.mock import patch

    from homeassistant.const import CONF_MAC
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from tests.conftest import TEST_MAC, TEST_NAME

    async def hang(*_args, **_kwargs):
        await asyncio.Event().wait()

    entry = MockConfigEntry(
        domain=DOMAIN,
        title=TEST_NAME,
        data={CONF_MAC: TEST_MAC, "name": TEST_NAME},
        unique_id=TEST_MAC,
    )
    entry.add_to_hass(hass)
    with patch("custom_components.elkbledom.device.BLEDOMInstance.update", side_effect=hang):
        assert await asyncio.wait_for(hass.config_entries.async_setup(entry.entry_id), timeout=10)
        await hass.async_block_till_done(wait_background_tasks=False)
    assert entry.state is ConfigEntryState.LOADED
    assert await hass.config_entries.async_unload(entry.entry_id)
