"""Config flow for HeatSync.

Entries are keyed by the device's MAC address, read from /api/system once
the token is known. Entries made before that used "heatsync_<host>"; they
keep working, and are matched by host instead.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_TOKEN
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .api import HeatSyncAuthError, HeatSyncClient, HeatSyncError
from .const import DOMAIN

DEFAULT_HOST = "heatsync.local"


class HeatSyncConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for HeatSync."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovered_host: str | None = None

    async def _probe(self, host: str, token: str) -> tuple[str | None, dict[str, str]]:
        """Check host and token; return the device's ID and any form errors."""
        client = HeatSyncClient(async_get_clientsession(self.hass), host, token)
        try:
            await client.status()
        except HeatSyncAuthError:
            return None, {"base": "invalid_auth"}
        except HeatSyncError:
            return None, {"base": "cannot_connect"}
        try:
            mac = (await client.system()).get("mac")
        except HeatSyncError:
            mac = None
        return (format_mac(mac) if mac else f"heatsync_{host}"), {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            token = user_input[CONF_TOKEN].strip()
            self._async_abort_entries_match({CONF_HOST: host})
            device_id, errors = await self._probe(host, token)
            if device_id is not None:
                await self.async_set_unique_id(device_id, raise_on_progress=False)
                self._abort_if_unique_id_configured(updates={CONF_HOST: host})
                return self.async_create_entry(
                    title=f"HeatSync ({host})",
                    data={CONF_HOST: host, CONF_TOKEN: token},
                )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {vol.Required(CONF_HOST): str, vol.Required(CONF_TOKEN): str}
                ),
                user_input or {CONF_HOST: self._discovered_host or DEFAULT_HOST},
            ),
            errors=errors,
        )

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """The device advertised itself over mDNS. Its MAC needs the token,
        so a known device is recognised here by its address."""
        host = discovery_info.host
        self._async_abort_entries_match({CONF_HOST: host})
        await self.async_set_unique_id(f"discovered_{host}")
        self._abort_if_unique_id_configured()
        self._discovered_host = host
        self.context["title_placeholders"] = {"host": host}
        return await self.async_step_user()

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            token = user_input[CONF_TOKEN].strip()
            device_id, errors = await self._probe(entry.data[CONF_HOST], token)
            if device_id is not None:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_TOKEN: token}
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_TOKEN): str}),
            errors=errors,
            description_placeholders={"host": entry.data[CONF_HOST]},
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the host, for example after the device's address changed."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            device_id, errors = await self._probe(host, entry.data[CONF_TOKEN])
            if device_id is not None:
                if not (entry.unique_id or "").startswith("heatsync_"):
                    await self.async_set_unique_id(device_id)
                    self._abort_if_unique_id_mismatch(reason="wrong_device")
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_HOST: host}
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Required(CONF_HOST): str}),
                user_input or {CONF_HOST: entry.data[CONF_HOST]},
            ),
            errors=errors,
        )
