"""Explicit, isolated challenge-only research flow."""
from __future__ import annotations

import aiohttp
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector
from homeassistant.helpers.storage import Store

from .probe import DOMAIN, PROFILES, ProbeGate, probe, validate


class ResearchFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            email = user_input["email"].strip().lower()
            profile = user_input["profile"]
            # Compare only the configured identity, never inspect token data.
            for entry in self.hass.config_entries.async_entries("monimoto"):
                existing = entry.data.get("email")
                if isinstance(existing, str) and existing.strip().lower() == email:
                    return self.async_abort(reason="primary_account")
                if isinstance(entry.unique_id, str) and entry.unique_id.strip().lower() == email:
                    return self.async_abort(reason="primary_account")
            if not user_input["confirm_test_account"]:
                errors["base"] = "consent"
            else:
                try:
                    validate(email, user_input["client_id"], user_input["client_secret"], profile)
                except ValueError:
                    errors["base"] = "invalid_input"
            if not errors:
                gate = self.hass.data.setdefault(DOMAIN, ProbeGate(Store(self.hass, 1, DOMAIN + ".cooldown")))

                async def run_one():
                    async with aiohttp.ClientSession(trust_env=False) as session:
                        return await probe(session, email, user_input["client_id"], user_input["client_secret"], profile)

                try:
                    result = await gate.run(run_one)
                except (OSError, ValueError):
                    return self.async_abort(reason="storage_error")
                if result is None:
                    return self.async_abort(reason="cooldown")
                return self.async_abort(
                    reason="probe_result",
                    description_placeholders={
                        "profile": result.profile,
                        "status": str(result.status) if result.status is not None else "n/a",
                        "category": result.category,
                    },
                )
        return self.async_show_form(
            step_id="user", errors=errors,
            data_schema=vol.Schema({
                vol.Required("email"): str,
                vol.Required("client_id"): str,
                vol.Required("client_secret"): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
                vol.Required("profile", default="client_identity"): vol.In(PROFILES),
                vol.Required("confirm_test_account", default=False): bool,
            }),
        )
