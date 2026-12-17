"""Diagnostics export."""
from __future__ import annotations

from homeassistant.components.diagnostics import REDACTED
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.heatsync.diagnostics import async_get_config_entry_diagnostics

from .conftest import register_device


async def test_diagnostics_redacts(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    result = await async_get_config_entry_diagnostics(hass, setup_integration)
    assert result["entry"] == {"host": REDACTED, "token": REDACTED}
    assert result["system"]["ssid"] == REDACTED
    assert result["extras"]["carbon"]["postcode"] == REDACTED
    assert result["device_diagnose"]["system"]["ssid"] == REDACTED
    assert "20.00.00" in result["live"]


async def test_diagnostics_device_unreachable(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    setup_integration: MockConfigEntry,
) -> None:
    register_device(aioclient_mock, diagnose={"exc": TimeoutError()})
    result = await async_get_config_entry_diagnostics(hass, setup_integration)
    assert "device_diagnose" not in result
    assert "no answer" in result["device_diagnose_error"]
