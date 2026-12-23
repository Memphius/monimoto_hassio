from __future__ import annotations

from dataclasses import dataclass
import logging

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import MonimotoApiClient, MonimotoAuthError, TokenData
from .const import (
    CONF_API_HOST,
    CONF_CLIENT_ID, CONF_CLIENT_SECRET, CONF_ALLOW_COMMANDS, DEFAULT_API_HOST,
    CONF_EMAIL,
    CONF_VERIFY_SSL,
    DOMAIN,
    PLATFORMS,
    SERVICE_REFRESH,
    SERVICE_SNOOZE,
    SERVICE_START_TRACKING,
    SERVICE_STOP_TRACKING,
    SERVICE_TRIGGER_ALARM,
    TOKEN_STORAGE_KEY, REFRESH_PENDING_KEY,
)
from .coordinator import MonimotoCoordinator

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class RuntimeData:
    client: MonimotoApiClient
    coordinator: MonimotoCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    session = async_get_clientsession(hass)

    def save_token(token):
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, TOKEN_STORAGE_KEY: token.as_storage_dict(),
                         REFRESH_PENDING_KEY: False}
        )

    def save_refresh_pending(pending):
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, REFRESH_PENDING_KEY: pending}
        )

    try:
        client = MonimotoApiClient(
            session, email=entry.data[CONF_EMAIL],
            api_host=entry.data.get(CONF_API_HOST, DEFAULT_API_HOST),
            verify_ssl=entry.data.get(CONF_VERIFY_SSL, True),
            client_id=entry.data.get(CONF_CLIENT_ID),
            client_secret=entry.data.get(CONF_CLIENT_SECRET),
            allow_commands=entry.options.get(CONF_ALLOW_COMMANDS, False),
            on_token=save_token,
            on_refresh_pending=save_refresh_pending,
        )
    except MonimotoAuthError:
        raise ConfigEntryAuthFailed("Unsafe API configuration") from None

    token_data = entry.data.get(TOKEN_STORAGE_KEY)
    if token_data:
        try:
            client.set_token(TokenData.from_storage_dict(token_data),
                             refresh_pending=entry.data.get(REFRESH_PENDING_KEY, False))
        except (ValueError, KeyError, TypeError, AttributeError, MonimotoAuthError):
            raise ConfigEntryAuthFailed("Invalid stored token data") from None

    coordinator = MonimotoCoordinator(hass, entry, client)

    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = RuntimeData(client=client, coordinator=coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    runtimes = hass.data.setdefault(DOMAIN, {})
    runtimes[entry.entry_id] = entry.runtime_data
    previous_options = dict(entry.options)

    async def options_updated(hass, updated):
        if dict(updated.options) != previous_options:
            await hass.config_entries.async_reload(updated.entry_id)

    entry.async_on_unload(entry.add_update_listener(options_updated))

    if hass.services.has_service(DOMAIN, SERVICE_REFRESH):
        return True

    def choose_runtime(blename):
        matches = [r for r in runtimes.values() if r.coordinator.last_update_success
                   and any(d.blename == blename for d in (r.coordinator.data or {}).values())]
        if len(matches) != 1:
            raise HomeAssistantError("Tracker missing, unavailable or ambiguous")
        return matches[0]

    async def async_handle_refresh(call: ServiceCall) -> None:
        for runtime in list(runtimes.values()):
            await runtime.coordinator.async_request_refresh()

    async def async_handle_start_tracking(call: ServiceCall) -> None:
        blename = call.data["blename"]
        runtime = choose_runtime(blename)
        await runtime.client.async_set_tracking(blename, True)
        await runtime.coordinator.async_request_refresh()

    async def async_handle_stop_tracking(call: ServiceCall) -> None:
        blename = call.data["blename"]
        runtime = choose_runtime(blename)
        await runtime.client.async_set_tracking(blename, False)
        await runtime.coordinator.async_request_refresh()

    async def async_handle_snooze(call: ServiceCall) -> None:
        blename = call.data["blename"]
        runtime = choose_runtime(blename)
        duration_sec = call.data["duration_sec"]
        await runtime.client.async_set_snooze(blename, duration_sec)
        await runtime.coordinator.async_request_refresh()

    async def async_handle_trigger_alarm(call: ServiceCall) -> None:
        blename = call.data["blename"]
        runtime = choose_runtime(blename)
        await runtime.client.async_trigger_alarm(blename, True)
        await runtime.coordinator.async_request_refresh()

    hass.services.async_register(DOMAIN, SERVICE_REFRESH, async_handle_refresh)
    hass.services.async_register(
        DOMAIN,
        SERVICE_START_TRACKING,
        async_handle_start_tracking,
        schema=vol.Schema({vol.Required("blename"): str}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_STOP_TRACKING,
        async_handle_stop_tracking,
        schema=vol.Schema({vol.Required("blename"): str}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SNOOZE,
        async_handle_snooze,
        schema=vol.Schema(
            {
                vol.Required("blename"): str,
                vol.Required("duration_sec"): vol.All(int, vol.Range(min=60, max=86400)),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_TRIGGER_ALARM,
        async_handle_trigger_alarm,
        schema=vol.Schema({vol.Required("blename"): str}),
    )

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    runtimes = hass.data.get(DOMAIN, {})
    runtimes.pop(entry.entry_id, None)
    if not runtimes:
        for service in (SERVICE_REFRESH, SERVICE_START_TRACKING, SERVICE_STOP_TRACKING,
                        SERVICE_SNOOZE, SERVICE_TRIGGER_ALARM):
            hass.services.async_remove(DOMAIN, service)
        hass.data.pop(DOMAIN, None)
    return True
