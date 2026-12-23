from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResult

from .const import CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL, CONF_ALLOW_COMMANDS


class MonimotoOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        current_poll = self.config_entry.options.get(
            CONF_POLL_INTERVAL,
            self.config_entry.data.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL),
        )

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_POLL_INTERVAL, default=current_poll): vol.All(vol.Coerce(int), vol.Range(min=900, max=86400)),
                    vol.Required(CONF_ALLOW_COMMANDS, default=self.config_entry.options.get(CONF_ALLOW_COMMANDS, False)): bool,
                }
            ),
        )
