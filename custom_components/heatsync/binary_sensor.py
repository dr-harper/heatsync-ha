"""Binary sensors: water pump, compressor, fault."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HeatSyncConfigEntry, HeatSyncCoordinator
from .entity import HeatSyncEntity

PARALLEL_UPDATES = 0


def _flag(field: str) -> Callable[[dict[str, Any]], bool | None]:
    def read(device: dict[str, Any]) -> bool | None:
        value = device.get(field)
        return bool(value) if value is not None else None

    return read


def _fault(device: dict[str, Any]) -> bool | None:
    code = device.get("errorCode")
    return bool(code) if code is not None else None


@dataclass(frozen=True, kw_only=True)
class HeatSyncBinarySensorDescription(BinarySensorEntityDescription):
    device_type: str
    is_on_fn: Callable[[dict[str, Any]], bool | None]


BINARY_SENSORS: tuple[HeatSyncBinarySensorDescription, ...] = (
    HeatSyncBinarySensorDescription(
        key="pumpOn",
        translation_key="water_pump",
        device_type="indoor",
        device_class=BinarySensorDeviceClass.RUNNING,
        is_on_fn=_flag("pumpOn"),
    ),
    HeatSyncBinarySensorDescription(
        key="compOn",
        translation_key="compressor",
        device_type="outdoor",
        device_class=BinarySensorDeviceClass.RUNNING,
        is_on_fn=_flag("compOn"),
    ),
    HeatSyncBinarySensorDescription(
        key="fault",
        translation_key="fault",
        device_type="outdoor",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=_fault,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HeatSyncConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities = [
        HeatSyncBinarySensor(coordinator, address, description)
        for description in BINARY_SENSORS
        if (address := coordinator.first_address(description.device_type))
    ]
    async_add_entities(entities)


class HeatSyncBinarySensor(HeatSyncEntity, BinarySensorEntity):
    entity_description: HeatSyncBinarySensorDescription

    def __init__(
        self,
        coordinator: HeatSyncCoordinator,
        address: str,
        description: HeatSyncBinarySensorDescription,
    ) -> None:
        super().__init__(coordinator, address, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.is_on_fn(self.device)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.key != "fault" or not self.is_on:
            return None
        return {
            "code": self.device.get("errorCode"),
            "description": self.device.get("errorDescription"),
        }
