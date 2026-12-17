"""Async HTTP client for the HeatSync device.

Wraps the device's bearer-token /api/* endpoints: one method per
endpoint the integration uses.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp

from .const import HTTP_TIMEOUT_SEC

_LOGGER = logging.getLogger(__name__)


class HeatSyncError(Exception):
    """Base class for HeatSync client errors."""


class HeatSyncAuthError(HeatSyncError):
    """The bearer token was rejected."""


class HeatSyncConnectionError(HeatSyncError):
    """The device could not be reached, or answered with a server error."""


class HeatSyncCommandError(HeatSyncError):
    """The device refused a command, for example because bus writes are off."""


class HeatSyncClient:
    """Thin async wrapper around the device's HTTP API."""

    def __init__(self, session: aiohttp.ClientSession, host: str, token: str) -> None:
        self._session = session
        self._base = f"http://{host}"
        self._headers = {"Authorization": f"Bearer {token}"}

    # Reads
    async def status(self) -> dict[str, Any]:
        return await self._request("GET", "/api/status")

    async def system(self) -> dict[str, Any]:
        return await self._request("GET", "/api/system")

    async def live(self) -> dict[str, Any]:
        return await self._request("GET", "/api/live")

    async def diagnose(self) -> dict[str, Any]:
        return await self._request("GET", "/api/diagnose")

    async def config(self) -> dict[str, Any]:
        return await self._request("GET", "/api/config")

    async def cost_status(self) -> dict[str, Any]:
        return await self._request("GET", "/api/cost/status")

    async def carbon_status(self) -> dict[str, Any]:
        return await self._request("GET", "/api/carbon/status")

    async def energy_daily(self) -> dict[str, Any]:
        return await self._request("GET", "/api/energy/daily")

    # Controls
    async def set_water_law_offset(self, value: float) -> None:
        await self._request("POST", "/api/control/water-law-offset", data={"value": str(value)})

    async def set_dhw_target(self, value: float) -> None:
        await self._request("POST", "/api/control/dhw-target", params={"value": str(value)})

    async def set_dhw_power(self, on: bool) -> None:
        await self._request("POST", "/api/control/dhw-power", params={"on": "1" if on else "0"})

    async def set_dhw_mode(self, mode: str) -> None:
        """Mode is one of eco, standard, power, force."""
        await self._request("POST", "/api/control/dhw-mode", params={"mode": mode})

    async def set_heating_mode(self, mode: str) -> None:
        """Mode is one of heat, cool, auto, off."""
        await self._request("POST", "/api/control/heating-mode", params={"mode": mode})

    async def set_heating_target(self, value: float) -> None:
        await self._request("POST", "/api/control/heating-target", params={"value": str(value)})

    async def set_away(self, on: bool) -> None:
        await self._request("POST", "/api/control/away", params={"on": "1" if on else "0"})

    async def set_quiet_mode(self, on: bool) -> None:
        await self._request("POST", "/api/control/quiet-mode", params={"value": "1" if on else "0"})

    async def heating_boost(self) -> None:
        await self._request("POST", "/api/control/heating-boost")

    async def dhw_boost(self) -> None:
        await self._request("POST", "/api/control/dhw-boost")

    async def _request(
        self,
        method: str,
        path: str,
        params: dict[str, str] | None = None,
        data: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        url = f"{self._base}{path}"
        _LOGGER.debug("%s %s params=%s data=%s", method, path, params, data)
        try:
            async with asyncio.timeout(HTTP_TIMEOUT_SEC):
                async with self._session.request(
                    method, url, headers=self._headers, params=params, data=data
                ) as resp:
                    body = await _json_or_empty(resp)
                    if resp.status == 401:
                        raise HeatSyncAuthError(f"{method} {path}: token rejected")
                    if 400 <= resp.status < 500:
                        raise HeatSyncCommandError(
                            str(body.get("error") or f"HTTP {resp.status}")
                        )
                    if resp.status >= 500:
                        raise HeatSyncConnectionError(f"{method} {path}: HTTP {resp.status}")
                    return body
        except TimeoutError as exc:
            raise HeatSyncConnectionError(
                f"{method} {path}: no answer within {HTTP_TIMEOUT_SEC} s"
            ) from exc
        except aiohttp.ClientError as exc:
            raise HeatSyncConnectionError(f"{method} {path}: {exc}") from exc


async def _json_or_empty(resp: aiohttp.ClientResponse) -> dict[str, Any]:
    """Control endpoints may answer with an empty or non-JSON body."""
    try:
        body = await resp.json(content_type=None)
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}
