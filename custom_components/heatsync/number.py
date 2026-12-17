"""Number: water-law offset."""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HeatSyncConfigEntry, HeatSyncCoordinator
from .entity import HeatSyncEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HeatSyncConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    if indoor := coordinator.first_address("indoor"):
        async_add_entities([WaterLawOffsetNumber(coordinator, indoor)])


class WaterLawOffsetNumber(HeatSyncEntity, NumberEntity):
    """Shifts the weather-compensation curve up or down."""

    _attr_translation_key = "water_law_offset"
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = -5
    _attr_native_max_value = 5
    _attr_native_step = 0.5
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: HeatSyncCoordinator, address: str) -> None:
        super().__init__(coordinator, address, "water_law_offset")

    @property
    def native_value(self) -> float | None:
        return self.device.get("waterLawOffset")

    async def async_set_native_value(self, value: float) -> None:
        await self._async_command(self.coordinator.client.set_water_law_offset(value))
