"""DataUpdateCoordinator for HeatSync.

One coordinator per config entry. `data` is /api/live keyed by NASA bus
address. Slower-moving endpoints are fetched on their own cadence and kept
on the coordinator: `system_data` (/api/diagnose system block) and
`extras_data` (cost, carbon, daily energy and the away flag from
/api/config). A failure on one of those keeps its previous value rather
than failing the whole refresh.
"""
from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import HeatSyncAuthError, HeatSyncClient, HeatSyncError
from .const import (
    DAILY_INTERVAL_SEC,
    DIAGNOSE_INTERVAL_SEC,
    DOMAIN,
    EXTRAS_INTERVAL_SEC,
    UPDATE_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

type HeatSyncConfigEntry = ConfigEntry[HeatSyncCoordinator]


class HeatSyncCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """Polls the device and shares the result with every entity."""

    config_entry: HeatSyncConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: HeatSyncConfigEntry,
        client: HeatSyncClient,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.client = client
        self.system_data: dict[str, Any] = {}
        self.extras_data: dict[str, Any] = {}
        # -inf so the first refresh fetches everything, however recently
        # the host booted (time.monotonic counts from boot on Linux).
        self._last_diag_at = float("-inf")
        self._last_extras_at = float("-inf")
        self._last_daily_at = float("-inf")

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        try:
            raw = await self.client.live()
        except HeatSyncAuthError as exc:
            raise ConfigEntryAuthFailed(str(exc)) from exc
        except HeatSyncError as exc:
            raise UpdateFailed(str(exc)) from exc

        now = time.monotonic()
        if now - self._last_diag_at >= DIAGNOSE_INTERVAL_SEC:
            self._last_diag_at = now
            if (diag := await _optional(self.client.diagnose)) is not None:
                self.system_data = diag.get("system") or {}

        if now - self._last_extras_at >= EXTRAS_INTERVAL_SEC:
            self._last_extras_at = now
            extras = dict(self.extras_data)
            if (cost := await _optional(self.client.cost_status)) is not None:
                extras["cost"] = cost
            if (carbon := await _optional(self.client.carbon_status)) is not None:
                extras["carbon"] = carbon
            if (config := await _optional(self.client.config)) is not None:
                extras["away"] = bool(config.get("awayActive"))
            self.extras_data = extras

        if now - self._last_daily_at >= DAILY_INTERVAL_SEC:
            self._last_daily_at = now
            if (daily := await _optional(self.client.energy_daily)) is not None:
                self.extras_data = {**self.extras_data, "daily": daily}

        devices = raw.get("devices") or []
        return {dev["address"]: dev for dev in devices if dev.get("address")}

    def first_address(self, device_type: str) -> str | None:
        """The first NASA address of a type ("indoor" or "outdoor")."""
        return next(
            (addr for addr, dev in self.data.items() if dev.get("type") == device_type),
            None,
        )

    def addresses(self, device_type: str) -> list[str]:
        return [addr for addr, dev in self.data.items() if dev.get("type") == device_type]

    def set_away(self, on: bool) -> None:
        """Record a successful away toggle before the next /api/config poll."""
        self.extras_data = {**self.extras_data, "away": on}


async def _optional(
    fetch: Callable[[], Awaitable[dict[str, Any]]],
) -> dict[str, Any] | None:
    try:
        return await fetch()
    except HeatSyncError as exc:
        _LOGGER.debug("Optional fetch failed: %s", exc)
        return None
