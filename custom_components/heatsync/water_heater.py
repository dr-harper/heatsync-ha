"""Water heater: hot-water power, target and mode."""
from __future__ import annotations

from typing import Any

from homeassistant.components.water_heater import WaterHeaterEntity, WaterHeaterEntityFeature
from homeassistant.const import ATTR_TEMPERATURE, STATE_OFF, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HeatSyncConfigEntry, HeatSyncCoordinator
from .entity import HeatSyncEntity

PARALLEL_UPDATES = 1

# Samsung's own names for the hot-water modes, as the wired remote shows
# them. HA's built-in water-heater states would rename two of them.
DHW_MODES = ["Eco", "Standard", "Power", "Force"]
_BUS_TO_LABEL = {mode.lower(): mode for mode in DHW_MODES}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HeatSyncConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        HeatSyncWaterHeater(coordinator, address)
        for address in coordinator.addresses("indoor")
    )


class HeatSyncWaterHeater(HeatSyncEntity, WaterHeaterEntity):
    _attr_translation_key = "hot_water"
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_supported_features = (
        WaterHeaterEntityFeature.TARGET_TEMPERATURE
        | WaterHeaterEntityFeature.OPERATION_MODE
        | WaterHeaterEntityFeature.ON_OFF
    )
    _attr_operation_list = [STATE_OFF, *DHW_MODES]
    _attr_min_temp = 30
    _attr_max_temp = 65

    def __init__(self, coordinator: HeatSyncCoordinator, address: str) -> None:
        super().__init__(coordinator, address, "dhw")

    @property
    def current_temperature(self) -> float | None:
        return self.device.get("tankTemp")

    @property
    def target_temperature(self) -> float | None:
        return self.device.get("dhwTarget")

    @property
    def current_operation(self) -> str | None:
        if not self.device.get("dhwPower"):
            return STATE_OFF
        raw = self.device.get("dhwMode") or ""
        return _BUS_TO_LABEL.get(raw, raw or None)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if (temperature := kwargs.get(ATTR_TEMPERATURE)) is None:
            return
        await self._async_command(self.coordinator.client.set_dhw_target(float(temperature)))

    async def async_set_operation_mode(self, operation_mode: str) -> None:
        await self._async_command(self._set_operation(operation_mode))

    async def _set_operation(self, operation_mode: str) -> None:
        client = self.coordinator.client
        if operation_mode == STATE_OFF:
            await client.set_dhw_power(False)
            return
        await client.set_dhw_power(True)
        await client.set_dhw_mode(operation_mode.lower())

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_command(self.coordinator.client.set_dhw_power(True))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_command(self.coordinator.client.set_dhw_power(False))
