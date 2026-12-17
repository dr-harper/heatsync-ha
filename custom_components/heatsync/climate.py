"""Climate: the heat pump's space-heating mode and room target."""
from __future__ import annotations

from typing import Any

from homeassistant.components.climate import ClimateEntity
from homeassistant.components.climate.const import ClimateEntityFeature, HVACMode
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HeatSyncConfigEntry, HeatSyncCoordinator
from .entity import HeatSyncEntity

PARALLEL_UPDATES = 1

_MODE_TO_HA = {
    "off": HVACMode.OFF,
    "heat": HVACMode.HEAT,
    "cool": HVACMode.COOL,
    "auto": HVACMode.AUTO,
}
_HA_TO_MODE = {v: k for k, v in _MODE_TO_HA.items()}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HeatSyncConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        HeatSyncClimate(coordinator, address) for address in coordinator.addresses("indoor")
    )


class HeatSyncClimate(HeatSyncEntity, ClimateEntity):
    _attr_translation_key = "heat_pump"
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )
    _attr_hvac_modes = list(_MODE_TO_HA.values())
    _attr_min_temp = 16
    _attr_max_temp = 32
    _attr_target_temperature_step = 0.5

    def __init__(self, coordinator: HeatSyncCoordinator, address: str) -> None:
        super().__init__(coordinator, address, "climate")

    @property
    def hvac_mode(self) -> HVACMode | None:
        if not self.device.get("power"):
            return HVACMode.OFF
        return _MODE_TO_HA.get(self.device.get("mode") or "", HVACMode.OFF)

    @property
    def current_temperature(self) -> float | None:
        return self.device.get("roomTemp")

    @property
    def target_temperature(self) -> float | None:
        return self.device.get("targetTemp")

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        await self._async_command(
            self.coordinator.client.set_heating_mode(_HA_TO_MODE[hvac_mode])
        )

    async def async_turn_on(self) -> None:
        await self.async_set_hvac_mode(HVACMode.HEAT)

    async def async_turn_off(self) -> None:
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if (temperature := kwargs.get(ATTR_TEMPERATURE)) is None:
            return
        await self._async_command(
            self.coordinator.client.set_heating_target(float(temperature))
        )
