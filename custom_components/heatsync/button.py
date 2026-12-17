"""Buttons: heating boost and hot-water boost."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import HeatSyncClient
from .coordinator import HeatSyncConfigEntry, HeatSyncCoordinator
from .entity import HeatSyncEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class HeatSyncButtonDescription(ButtonEntityDescription):
    press_fn: Callable[[HeatSyncClient], Awaitable[None]]


BUTTONS: tuple[HeatSyncButtonDescription, ...] = (
    HeatSyncButtonDescription(
        key="heating_boost",
        translation_key="heating_boost",
        press_fn=lambda client: client.heating_boost(),
    ),
    HeatSyncButtonDescription(
        key="dhw_boost",
        translation_key="dhw_boost",
        press_fn=lambda client: client.dhw_boost(),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HeatSyncConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    if indoor := coordinator.first_address("indoor"):
        async_add_entities(
            HeatSyncButton(coordinator, indoor, description) for description in BUTTONS
        )


class HeatSyncButton(HeatSyncEntity, ButtonEntity):
    entity_description: HeatSyncButtonDescription

    def __init__(
        self,
        coordinator: HeatSyncCoordinator,
        address: str,
        description: HeatSyncButtonDescription,
    ) -> None:
        super().__init__(coordinator, address, description.key)
        self.entity_description = description

    async def async_press(self) -> None:
        await self._async_command(self.entity_description.press_fn(self.coordinator.client))
