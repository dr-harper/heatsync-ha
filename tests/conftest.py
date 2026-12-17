"""Shared fixtures: a mocked HeatSync device behind aioclient_mock."""
from __future__ import annotations

from collections.abc import Generator
from copy import deepcopy
from typing import Any
from unittest.mock import AsyncMock, PropertyMock, patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.heatsync.const import DOMAIN

HOST = "192.168.1.50"
TOKEN = "t" * 32
MAC = "aa:bb:cc:dd:ee:ff"
BASE = f"http://{HOST}"

LIVE: dict[str, Any] = {
    "devices": [
        {
            "address": "20.00.00",
            "type": "indoor",
            "power": True,
            "mode": "heat",
            "roomTemp": 21.5,
            "targetTemp": 22.0,
            "dhwPower": True,
            "dhwMode": "standard",
            "dhwTarget": 50.0,
            "tankTemp": 48.2,
            "waterLawOffset": 0.5,
            "flowActual": 38.1,
            "flowRate": 14.2,
            "pumpOn": True,
            "quietMode": False,
            "thermalW": 4200,
        },
        {
            "address": "10.00.00",
            "type": "outdoor",
            "outdoorTemp": 7.3,
            "powerW": 1100,
            "energyKwh": 1234.5,
            "compFreq": 42,
            "compOn": True,
            "errorCode": 0,
        },
        {"type": "other"},
    ]
}
SYSTEM = {"mac": MAC.upper(), "fw": "0.9.1"}
DIAGNOSE = {
    "system": {
        "fw": "0.9.1",
        "chipTempC": 51.2,
        "wifiRssi": -61,
        "heapFree": 81234,
        "heapLargestBlock": 40000,
        "uptimeSec": 3600,
        "ssid": "home-wifi",
    }
}
COST = {
    "peakKwh": 3.2,
    "offPeakKwh": 1.1,
    "heatingPeakKwh": 2.0,
    "heatingOffPeakKwh": 0.5,
    "dhwKwh": 0.8,
    "todayPence": 123.4,
    "rateNowPence": 24.5,
    "bucket": "peak",
}
CARBON = {"currentG": 142, "region": "South West England", "postcode": "BS1"}
CONFIG = {"awayActive": False, "mqttPassword": "secret"}
DAILY = {
    "days": [
        {"kwhElec": 10.0, "kwhThermal": 35.0, "outdoorAvg": 6.2},
        {"kwhElec": 2.0, "kwhThermal": 6.0, "outdoorAvg": 7.0},
    ]
}

CONTROL_PATHS = (
    "water-law-offset",
    "dhw-target",
    "dhw-power",
    "dhw-mode",
    "heating-mode",
    "heating-target",
    "away",
    "quiet-mode",
    "heating-boost",
    "dhw-boost",
)


def register_device(
    aioclient_mock: AiohttpClientMocker, **overrides: dict[str, Any]
) -> None:
    """Register every endpoint. An override is kwargs for that endpoint's mock."""
    aioclient_mock.clear_requests()
    reads = {
        "status": {"json": {"version": "0.9.1"}},
        "system": {"json": SYSTEM},
        "live": {"json": deepcopy(LIVE)},
        "diagnose": {"json": deepcopy(DIAGNOSE)},
        "config": {"json": CONFIG},
        "cost/status": {"json": COST},
        "carbon/status": {"json": CARBON},
        "energy/daily": {"json": DAILY},
    }
    for path, kwargs in reads.items():
        aioclient_mock.get(f"{BASE}/api/{path}", **overrides.get(path, kwargs))
    for path in CONTROL_PATHS:
        aioclient_mock.post(
            f"{BASE}/api/control/{path}", **overrides.get(path, {"json": {"ok": True}})
        )


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load custom_components/heatsync in every test."""


@pytest.fixture
def entity_registry_enabled_by_default() -> Generator[None]:
    """Create entities that are disabled by default as enabled."""
    with patch(
        "homeassistant.helpers.entity.Entity.entity_registry_enabled_default",
        return_value=True,
        new_callable=PropertyMock,
    ):
        yield


@pytest.fixture
def mock_device(aioclient_mock: AiohttpClientMocker) -> AiohttpClientMocker:
    register_device(aioclient_mock)
    return aioclient_mock


@pytest.fixture
def config_entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"HeatSync ({HOST})",
        unique_id=MAC,
        data={"host": HOST, "token": TOKEN},
    )


@pytest.fixture
async def setup_integration(
    hass: HomeAssistant, mock_device: AiohttpClientMocker, config_entry: MockConfigEntry
) -> MockConfigEntry:
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


@pytest.fixture
def mock_setup_entry() -> Generator[AsyncMock]:
    with patch(
        "custom_components.heatsync.async_setup_entry", return_value=True
    ) as mocked:
        yield mocked
