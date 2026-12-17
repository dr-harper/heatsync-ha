"""Base entity for HeatSync.

Every entity sits on one device card. Bus entities read the /api/live blob
for their NASA address; device-level entities (system health, cost,
carbon) pass no address and read the coordinator's other snapshots.
"""
from __future__ import annotations

from collections.abc import Awaitable
from typing import Any

from homeassistant.const import CONF_HOST
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import HeatSyncAuthError, HeatSyncCommandError, HeatSyncError
from .const import DOMAIN
from .coordinator import HeatSyncCoordinator


class HeatSyncEntity(CoordinatorEntity[HeatSyncCoordinator]):
    """Base class for every HeatSync entity."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: HeatSyncCoordinator,
        address: str | None,
        key: str,
    ) -> None:
        super().__init__(coordinator)
        self._address = address
        entry = coordinator.config_entry
        prefix = f"{entry.unique_id}_{address}" if address else entry.unique_id
        self._attr_unique_id = f"{prefix}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id or entry.entry_id)},
            name="HeatSync",
            manufacturer="Samsung",
            model="NASA Heat Pump",
            sw_version=coordinator.system_data.get("fw"),
            configuration_url=f"http://{entry.data[CONF_HOST]}",
        )

    @property
    def device(self) -> dict[str, Any]:
        """The /api/live blob for this entity's NASA address."""
        if self._address is None:
            return {}
        return self.coordinator.data.get(self._address, {})

    @property
    def available(self) -> bool:
        return super().available and (self._address is None or bool(self.device))

    async def _async_command(self, command: Awaitable[None]) -> None:
        """Send a control command, translating failures for the UI."""
        try:
            await command
        except HeatSyncAuthError as exc:
            self.coordinator.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="auth_failed"
            ) from exc
        except HeatSyncCommandError as exc:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_refused",
                translation_placeholders={"error": str(exc)},
            ) from exc
        except HeatSyncError as exc:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(exc)},
            ) from exc
        await self.coordinator.async_request_refresh()
