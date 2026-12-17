"""Setup, unload and the coordinator's handling of each endpoint."""
from __future__ import annotations

from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.heatsync.const import DOMAIN

from .conftest import BASE, MAC, register_device


async def test_setup_and_unload(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    entry = setup_integration
    assert entry.state is ConfigEntryState.LOADED

    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, MAC)})
    assert device is not None
    assert device.sw_version == "0.9.1"
    assert device.configuration_url == BASE
    assert er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.parametrize(
    ("live", "state"),
    [
        ({"status": 401}, ConfigEntryState.SETUP_ERROR),
        ({"status": 500}, ConfigEntryState.SETUP_RETRY),
        ({"exc": TimeoutError()}, ConfigEntryState.SETUP_RETRY),
        ({"status": 404}, ConfigEntryState.SETUP_RETRY),
    ],
)
async def test_setup_failures(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    live: dict[str, object],
    state: ConfigEntryState,
) -> None:
    register_device(aioclient_mock, live=live)
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is state


async def test_auth_failure_starts_reauth(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, config_entry: MockConfigEntry
) -> None:
    register_device(aioclient_mock, live={"status": 401})
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_slow_endpoints_keep_last_value(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    setup_integration: MockConfigEntry,
) -> None:
    """A failing slow endpoint keeps its previous snapshot."""
    coordinator = setup_integration.runtime_data
    before_system = coordinator.system_data
    before_extras = coordinator.extras_data

    register_device(
        aioclient_mock,
        diagnose={"status": 500},
        **{
            "cost/status": {"exc": TimeoutError()},
            "carbon/status": {"status": 500},
            "config": {"status": 500},
            "energy/daily": {"status": 500},
        },
    )
    with patch(
        "custom_components.heatsync.coordinator.time.monotonic", return_value=1e9
    ):
        await coordinator.async_refresh()

    assert coordinator.last_update_success
    assert coordinator.system_data == before_system
    assert coordinator.extras_data == before_extras


async def test_slow_endpoints_are_throttled(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    setup_integration: MockConfigEntry,
) -> None:
    coordinator = setup_integration.runtime_data
    calls = aioclient_mock.call_count
    await coordinator.async_refresh()
    # Only /api/live is fetched again inside the slow endpoints' intervals.
    assert aioclient_mock.call_count == calls + 1


async def test_first_refresh_fetches_everything_soon_after_boot(
    hass: HomeAssistant, mock_device: AiohttpClientMocker, config_entry: MockConfigEntry
) -> None:
    """time.monotonic() is small on a freshly booted host."""
    config_entry.add_to_hass(hass)
    with patch("custom_components.heatsync.coordinator.time.monotonic", return_value=5.0):
        assert await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()
    coordinator = config_entry.runtime_data
    assert coordinator.system_data
    assert "daily" in coordinator.extras_data
    assert "cost" in coordinator.extras_data
