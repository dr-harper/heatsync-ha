"""Sensor and binary-sensor states."""
from __future__ import annotations

from unittest.mock import patch

import pytest
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from .conftest import register_device

pytestmark = pytest.mark.usefixtures("entity_registry_enabled_by_default")


@pytest.mark.parametrize(
    ("entity_id", "state"),
    [
        ("sensor.heatsync_tank_temp", "48.2"),
        ("sensor.heatsync_flow_rate", "14.2"),
        ("sensor.heatsync_thermal_power", "4200"),
        ("sensor.heatsync_outdoor_temp", "7.3"),
        ("sensor.heatsync_power", "1100"),
        ("sensor.heatsync_energy", "1234.5"),
        ("sensor.heatsync_error_code", "0"),
        ("sensor.heatsync_chip_temperature", "51.2"),
        ("sensor.heatsync_wifi_signal", "78"),
        ("sensor.heatsync_wifi_rssi", "-61"),
        ("sensor.heatsync_heap_free", "81234"),
        ("sensor.heatsync_uptime", "3600"),
        ("sensor.heatsync_energy_today", "4.3"),
        ("sensor.heatsync_energy_today_heating", "2.5"),
        ("sensor.heatsync_energy_today_hot_water", "0.8"),
        ("sensor.heatsync_energy_today_defrost", "unknown"),
        ("sensor.heatsync_cost_today", "1.23"),
        ("sensor.heatsync_tariff_rate", "0.245"),
        ("sensor.heatsync_tariff_bucket", "peak"),
        ("sensor.heatsync_carbon_intensity", "142"),
        ("sensor.heatsync_energy_yesterday", "10.0"),
        ("sensor.heatsync_energy_yesterday_thermal", "35.0"),
        ("sensor.heatsync_cop_yesterday", "3.5"),
        ("sensor.heatsync_outdoor_temp_yesterday_avg", "6.2"),
        ("binary_sensor.heatsync_water_pump", "on"),
        ("binary_sensor.heatsync_compressor", "on"),
        ("binary_sensor.heatsync_fault", "off"),
    ],
)
async def test_states(
    hass: HomeAssistant, setup_integration: MockConfigEntry, entity_id: str, state: str
) -> None:
    current = hass.states.get(entity_id)
    assert current is not None, entity_id
    assert current.state == state


async def test_names_and_unique_ids_are_stable(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    """Unique IDs must not change between releases, or users lose history."""
    registry = er.async_get(hass)
    expected = {
        "sensor.heatsync_tank_temp": "aa:bb:cc:dd:ee:ff_20.00.00_tankTemp",
        "sensor.heatsync_chip_temperature": "aa:bb:cc:dd:ee:ff_chip_temp",
        "sensor.heatsync_energy_today_heating": "aa:bb:cc:dd:ee:ff_energy_today_heating",
        "climate.heatsync_heat_pump": "aa:bb:cc:dd:ee:ff_20.00.00_climate",
        "water_heater.heatsync_hot_water": "aa:bb:cc:dd:ee:ff_20.00.00_dhw",
        "binary_sensor.heatsync_fault": "aa:bb:cc:dd:ee:ff_10.00.00_fault",
    }
    for entity_id, unique_id in expected.items():
        entry = registry.async_get(entity_id)
        assert entry is not None, entity_id
        assert entry.unique_id == unique_id


async def test_cost_resets_daily(
    hass: HomeAssistant, setup_integration: MockConfigEntry
) -> None:
    state = hass.states.get("sensor.heatsync_cost_today")
    assert state is not None
    assert state.attributes["state_class"] == "total"
    assert state.attributes["last_reset"]


async def test_attributes(hass: HomeAssistant, setup_integration: MockConfigEntry) -> None:
    carbon = hass.states.get("sensor.heatsync_carbon_intensity")
    assert carbon is not None
    assert carbon.attributes["region"] == "South West England"
    fault = hass.states.get("binary_sensor.heatsync_fault")
    assert fault is not None
    assert "code" not in fault.attributes


async def test_fault_and_missing_data(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    live = {
        "devices": [
            {"address": "20.00.00", "type": "indoor"},
            {
                "address": "10.00.00",
                "type": "outdoor",
                "errorCode": 455,
                "errorDescription": "Outdoor fan motor stuck",
                "compOn": None,
            },
        ]
    }
    register_device(
        aioclient_mock,
        live={"json": live},
        diagnose={"status": 500},
        **{
            "energy/daily": {"json": {"days": [{"kwhElec": 0, "kwhThermal": 1}, {}]}},
            "cost/status": {"json": {}},
        },
    )
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    fault = hass.states.get("binary_sensor.heatsync_fault")
    assert fault is not None
    assert fault.state == "on"
    assert fault.attributes["code"] == 455
    assert fault.attributes["description"] == "Outdoor fan motor stuck"
    assert hass.states.get("binary_sensor.heatsync_compressor").state == "unknown"
    assert hass.states.get("sensor.heatsync_chip_temperature").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.heatsync_energy_today").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.heatsync_cop_yesterday").state == "unknown"


async def test_wifi_quality_clamps(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    setup_integration: MockConfigEntry,
) -> None:
    coordinator = setup_integration.runtime_data
    for step, (rssi, expected) in enumerate(((-40, "100"), (-110, "0")), start=1):
        register_device(aioclient_mock, diagnose={"json": {"system": {"wifiRssi": rssi}}})
        with patch(
            "custom_components.heatsync.coordinator.time.monotonic",
            return_value=1e9 * step,
        ):
            await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get("sensor.heatsync_wifi_signal").state == expected


async def test_device_without_outdoor_unit(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    register_device(
        aioclient_mock,
        live={"json": {"devices": [{"address": "20.00.00", "type": "indoor"}]}},
    )
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.heatsync_outdoor_temp") is None
    assert hass.states.get("binary_sensor.heatsync_fault") is None
    assert hass.states.get("sensor.heatsync_tank_temp") is not None


async def test_entity_unavailable_when_address_disappears(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    setup_integration: MockConfigEntry,
) -> None:
    register_device(
        aioclient_mock,
        live={"json": {"devices": [{"address": "20.00.00", "type": "indoor"}]}},
    )
    await setup_integration.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.heatsync_outdoor_temp").state == STATE_UNAVAILABLE
