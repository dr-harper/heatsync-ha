"""Switches: quiet mode and away."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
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
        async_add_entities([QuietModeSwitch(coordinator, indoor), AwaySwitch(coordinator, indoor)])


class QuietModeSwitch(HeatSyncEntity, SwitchEntity):
    """Caps the compressor's speed for less noise, at the cost of capacity."""

    _attr_translation_key = "quiet_mode"

    def __init__(self, coordinator: HeatSyncCoordinator, address: str) -> None:
        super().__init__(coordinator, address, "quiet_mode")

    @property
    def is_on(self) -> bool | None:
        value = self.device.get("quietMode")
        return bool(value) if value is not None else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_command(self.coordinator.client.set_quiet_mode(True))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_command(self.coordinator.client.set_quiet_mode(False))


class AwaySwitch(HeatSyncEntity, SwitchEntity):
    """Drops the heating target by the device's configured setback."""

    _attr_translation_key = "away"

    def __init__(self, coordinator: HeatSyncCoordinator, address: str) -> None:
        super().__init__(coordinator, address, "away")

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.extras_data.get("away")

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)

    async def _set(self, on: bool) -> None:
        await self._async_command(self.coordinator.client.set_away(on))
        self.coordinator.set_away(on)
        self.async_write_ha_state()
