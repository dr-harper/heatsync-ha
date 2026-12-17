"""Downloadable diagnostics for a HeatSync config entry."""
from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST, CONF_TOKEN
from homeassistant.core import HomeAssistant

from .api import HeatSyncError
from .coordinator import HeatSyncConfigEntry

TO_REDACT = {
    CONF_TOKEN,
    CONF_HOST,
    "apiToken",
    "ssid",
    "bssid",
    "mac",
    "ip",
    "postcode",
    "lat",
    "lon",
    "latitude",
    "longitude",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: HeatSyncConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data
    out: dict[str, Any] = {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "last_update_success": coordinator.last_update_success,
        "live": coordinator.data,
        "system": async_redact_data(coordinator.system_data, TO_REDACT),
        "extras": async_redact_data(coordinator.extras_data, TO_REDACT),
    }
    try:
        out["device_diagnose"] = async_redact_data(
            await coordinator.client.diagnose(), TO_REDACT
        )
    except HeatSyncError as exc:
        out["device_diagnose_error"] = str(exc)
    return out
