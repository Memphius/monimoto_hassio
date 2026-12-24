from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers import selector

from .api import AuthenticationGuard, MonimotoApiClient, MonimotoAuthError, MonimotoRateLimitError
from .const import (
    CONF_API_HOST,
    CONF_CLIENT_ID,
    CONF_CLIENT_SECRET,
    CONF_EMAIL,
    CONF_POLL_INTERVAL,
    CONF_VERIFY_SSL,
    DEFAULT_API_HOST,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    TOKEN_STORAGE_KEY, REFRESH_PENDING_KEY,
)

_LOGGER = logging.getLogger(__name__)


class MonimotoConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._user_input: dict[str, Any] | None = None
        self._uid: str | None = None
        self._email_challenge: str | None = None
        self._client = None
        self._reauth_entry = None
        self._auth_guard = AuthenticationGuard()

    async def async_step_reauth(self, entry_data):
        self._reauth_entry = self._get_reauth_entry()
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self.async_step_user(user_input)

    @staticmethod
    def async_get_options_flow(config_entry):
        from .options_flow import MonimotoOptionsFlow
        return MonimotoOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            user_input = dict(user_input)
            if self._reauth_entry is not None:
                user_input[CONF_EMAIL] = self._reauth_entry.data[CONF_EMAIL]
                user_input[CONF_POLL_INTERVAL] = self._reauth_entry.data.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)
            user_input[CONF_API_HOST] = DEFAULT_API_HOST
            user_input[CONF_VERIFY_SSL] = True
            user_input[CONF_EMAIL] = user_input[CONF_EMAIL].strip().lower()
            previous_input = self._user_input
            self._user_input = user_input

            if self._reauth_entry is None:
                await self.async_set_unique_id(user_input[CONF_EMAIL])
                self._abort_if_unique_id_configured()

            if self._client is None or previous_input != user_input:
                self._client = MonimotoApiClient(
                    async_get_clientsession(self.hass),
                    email=user_input[CONF_EMAIL],
                    api_host=user_input[CONF_API_HOST],
                    verify_ssl=True,
                    client_id=user_input[CONF_CLIENT_ID],
                    client_secret=user_input[CONF_CLIENT_SECRET],
                    auth_guard=self._auth_guard,
                )

            try:
                challenge = await self._client.async_request_email_login()
            except MonimotoRateLimitError:
                errors["base"] = "rate_limited"
            except MonimotoAuthError as err:
                errors["base"] = {
                    "client_rejected": "client_rejected",
                    "forbidden": "forbidden",
                    "unauthorized": "invalid_auth",
                    "client_credentials_required": "invalid_auth",
                }.get(str(err), "cannot_connect")
            except Exception as err:
                _LOGGER.debug("Monimoto login failed")
                errors["base"] = "cannot_connect"
            else:
                self._uid = challenge.uid
                self._email_challenge = challenge.email_challenge
                return await self.async_step_authorize()

        fields = {
                vol.Required(CONF_EMAIL): str,
                vol.Required(CONF_CLIENT_ID): str,
                vol.Required(CONF_CLIENT_SECRET): selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)),
                vol.Required(CONF_POLL_INTERVAL, default=DEFAULT_POLL_INTERVAL): vol.All(vol.Coerce(int), vol.Range(min=900, max=86400)),
            }
        if self._reauth_entry is not None:
            fields = {k: v for k, v in fields.items() if k.schema not in (CONF_EMAIL, CONF_POLL_INTERVAL)}
        schema = vol.Schema(fields)

        return self.async_show_form(
            step_id="reauth_confirm" if self._reauth_entry is not None else "user",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_authorize(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}
        placeholders = {
            "email": self._user_input[CONF_EMAIL] if self._user_input else "",
        }

        if user_input is not None and self._user_input and self._uid and self._email_challenge:
            try:
                token = await self._client.async_confirm_email_code(
                    uid=self._uid,
                    email_challenge=self._email_challenge,
                    email_code=int(user_input["email_code"]),
                )
            except MonimotoRateLimitError:
                errors["base"] = "rate_limited"
            except MonimotoAuthError as err:
                errors["base"] = {
                    "client_rejected": "client_rejected",
                    "forbidden": "forbidden",
                }.get(str(err), "authorize_failed")
            except Exception as err:
                _LOGGER.debug("Monimoto confirmation failed")
                errors["base"] = "authorize_failed"
            else:
                data = dict(self._user_input)
                data[TOKEN_STORAGE_KEY] = token.as_storage_dict()
                data[REFRESH_PENDING_KEY] = False
                if self._reauth_entry is not None:
                    return self.async_update_reload_and_abort(self._reauth_entry, data_updates=data)
                return self.async_create_entry(title="Monimoto", data=data)

        schema = vol.Schema({vol.Required("email_code"): int})

        return self.async_show_form(
            step_id="authorize",
            data_schema=schema,
            errors=errors,
            description_placeholders=placeholders,
        )
