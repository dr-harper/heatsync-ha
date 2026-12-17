"""Climate, water heater, switch, number and button actions."""
from __future__ import annotations

from typing import Any

import pytest
from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN
from homeassistant.components.button import SERVICE_PRESS
from homeassistant.components.climate import (
    ATTR_HVAC_MODE,
    SERVICE_SET_HVAC_MODE,
    SERVICE_SET_TEMPERATURE,
)
from homeassistant.components.climate import DOMAIN as CLIMATE_DOMAIN
from homeassistant.components.number import (
    ATTR_VALUE,
    SERVICE_SET_VALUE,
)
from homeassistant.components.number import DOMAIN as NUMBER_DOMAIN
from homeassistant.components.switch import DOMAIN as SWITCH_DOMAIN
from homeassistant.components.water_heater import (
    ATTR_OPERATION_MODE,
    SERVICE_SET_OPERATION_MODE,
)
from homeassistant.components.water_heater import DOMAIN as WATER_HEATER_DOMAIN
from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_TEMPERATURE,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from .conftest import LIVE, register_device

CLIMATE = "climate.heatsync_heat_pump"
WATER_HEATER = "water_heater.heatsync_hot_water"


def _posts(aioclient_mock: AiohttpClientMocker) -> list[str]:
    """Control requests made, as 'path?query' strings."""
    out = []
    for method, url, data, _headers in aioclient_mock.mock_calls:
        if method.upper() != "POST":
            continue
        query = f"?{url.query_string}" if url.query_string else ""
        body = f" {data}" if data else ""
        out.append(f"{url.path.removeprefix('/api/control/')}{query}{body}")
    return out


async def test_initial_states(hass: HomeAssistant, setup_integration: MockConfigEntry) -> None:
    climate = hass.states.get(CLIMATE)
    assert climate.state == "heat"
    assert climate.attributes["current_temperature"] == 21.5
    assert climate.attributes["temperature"] == 22.0
    water = hass.states.get(WATER_HEATER)
    assert water.state == "Standard"
    assert water.attributes["current_temperature"] == 48.2
    assert hass.states.get("switch.heatsync_quiet_mode").state == "off"
    assert hass.states.get("switch.heatsync_away").state == "off"
    assert hass.states.get("number.heatsync_water_law_offset").state == "0.5"


@pytest.mark.parametrize(
    ("indoor", "climate_state", "water_state"),
    [
        ({"power": False}, "off", "Standard"),
        ({"mode": "unknown-mode"}, "off", "Standard"),
        ({"dhwPower": False}, "heat", "off"),
        ({"dhwMode": "turbo"}, "heat", "turbo"),
    ],
)
async def test_state_mapping(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    indoor: dict[str, Any],
    climate_state: str,
    water_state: str,
) -> None:
    live = {"devices": [{**LIVE["devices"][0], **indoor}]}
    register_device(aioclient_mock, live={"json": live})
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(CLIMATE).state == climate_state
    assert hass.states.get(WATER_HEATER).state == water_state


@pytest.mark.parametrize(
    ("domain", "service", "data", "expected"),
    [
        (CLIMATE_DOMAIN, SERVICE_SET_HVAC_MODE, {ATTR_HVAC_MODE: "cool"}, ["heating-mode?mode=cool"]),
        (CLIMATE_DOMAIN, SERVICE_TURN_OFF, {}, ["heating-mode?mode=off"]),
        (CLIMATE_DOMAIN, SERVICE_TURN_ON, {}, ["heating-mode?mode=heat"]),
        (CLIMATE_DOMAIN, SERVICE_SET_TEMPERATURE, {ATTR_TEMPERATURE: 21.5}, ["heating-target?value=21.5"]),
        (WATER_HEATER_DOMAIN, SERVICE_SET_TEMPERATURE, {ATTR_TEMPERATURE: 52}, ["dhw-target?value=52.0"]),
        (WATER_HEATER_DOMAIN, SERVICE_SET_OPERATION_MODE, {ATTR_OPERATION_MODE: "Eco"}, ["dhw-power?on=1", "dhw-mode?mode=eco"]),
        (WATER_HEATER_DOMAIN, SERVICE_SET_OPERATION_MODE, {ATTR_OPERATION_MODE: "off"}, ["dhw-power?on=0"]),
        (WATER_HEATER_DOMAIN, SERVICE_TURN_ON, {}, ["dhw-power?on=1"]),
        (WATER_HEATER_DOMAIN, SERVICE_TURN_OFF, {}, ["dhw-power?on=0"]),
    ],
)
async def test_climate_and_water_heater_actions(
    hass: HomeAssistant,
    mock_device: AiohttpClientMocker,
    setup_integration: MockConfigEntry,
    domain: str,
    service: str,
    data: dict[str, Any],
    expected: list[str],
) -> None:
    entity_id = CLIMATE if domain == CLIMATE_DOMAIN else WATER_HEATER
    await hass.services.async_call(
        domain, service, {ATTR_ENTITY_ID: entity_id, **data}, blocking=True
    )
    assert _posts(mock_device) == expected


async def test_set_temperature_without_temperature_is_ignored(
    hass: HomeAssistant, mock_device: AiohttpClientMocker, setup_integration: MockConfigEntry
) -> None:
    climate = hass.data["climate"].get_entity(CLIMATE)
    water = hass.data["water_heater"].get_entity(WATER_HEATER)
    await climate.async_set_temperature()
    await water.async_set_temperature()
    assert _posts(mock_device) == []


@pytest.mark.parametrize(
    ("domain", "service", "entity_id", "data", "expected"),
    [
        (SWITCH_DOMAIN, SERVICE_TURN_ON, "switch.heatsync_quiet_mode", {}, "quiet-mode?value=1"),
        (SWITCH_DOMAIN, SERVICE_TURN_OFF, "switch.heatsync_quiet_mode", {}, "quiet-mode?value=0"),
        (SWITCH_DOMAIN, SERVICE_TURN_OFF, "switch.heatsync_away", {}, "away?on=0"),
        (NUMBER_DOMAIN, SERVICE_SET_VALUE, "number.heatsync_water_law_offset", {ATTR_VALUE: -1.5}, "water-law-offset {'value': '-1.5'}"),
        (BUTTON_DOMAIN, SERVICE_PRESS, "button.heatsync_heating_boost", {}, "heating-boost"),
        (BUTTON_DOMAIN, SERVICE_PRESS, "button.heatsync_hot_water_boost", {}, "dhw-boost"),
    ],
)
async def test_other_actions(
    hass: HomeAssistant,
    mock_device: AiohttpClientMocker,
    setup_integration: MockConfigEntry,
    domain: str,
    service: str,
    entity_id: str,
    data: dict[str, Any],
    expected: str,
) -> None:
    await hass.services.async_call(
        domain, service, {ATTR_ENTITY_ID: entity_id, **data}, blocking=True
    )
    assert _posts(mock_device) == [expected]


async def test_away_shows_new_state_at_once(
    hass: HomeAssistant, mock_device: AiohttpClientMocker, setup_integration: MockConfigEntry
) -> None:
    await hass.services.async_call(
        SWITCH_DOMAIN, SERVICE_TURN_ON, {ATTR_ENTITY_ID: "switch.heatsync_away"}, blocking=True
    )
    assert _posts(mock_device) == ["away?on=1"]
    assert hass.states.get("switch.heatsync_away").state == "on"


@pytest.mark.parametrize(
    ("response", "translation_key"),
    [
        ({"status": 400, "json": {"ok": False, "error": "bus writes disabled"}}, "command_refused"),
        ({"status": 400, "text": "nope"}, "command_refused"),
        ({"exc": TimeoutError()}, "cannot_connect"),
        ({"status": 503}, "cannot_connect"),
    ],
)
async def test_action_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    setup_integration: MockConfigEntry,
    response: dict[str, Any],
    translation_key: str,
) -> None:
    register_device(aioclient_mock, **{"quiet-mode": response})
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            SWITCH_DOMAIN,
            SERVICE_TURN_ON,
            {ATTR_ENTITY_ID: "switch.heatsync_quiet_mode"},
            blocking=True,
        )
    assert err.value.translation_key == translation_key


async def test_action_auth_error_starts_reauth(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    setup_integration: MockConfigEntry,
) -> None:
    register_device(aioclient_mock, **{"heating-boost": {"status": 401}})
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            BUTTON_DOMAIN,
            SERVICE_PRESS,
            {ATTR_ENTITY_ID: "button.heatsync_heating_boost"},
            blocking=True,
        )
    assert err.value.translation_key == "auth_failed"
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]
