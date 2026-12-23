"""Privacy-minimizing diagnostics; never export raw server payloads."""
from .const import CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL, TOKEN_STORAGE_KEY


async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = entry.runtime_data.coordinator
    devices = list((coordinator.data or {}).values())
    return {
        "poll_interval": entry.options.get(CONF_POLL_INTERVAL,
            entry.data.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)),
        "token_present": bool(entry.data.get(TOKEN_STORAGE_KEY)),
        "last_update_success": coordinator.last_update_success,
        "api": entry.runtime_data.client.diagnostics(),
        "device_count": len(devices),
        "devices_with_report": sum(d.last_report is not None for d in devices),
        "devices_with_battery": sum(d.battery_percentage is not None for d in devices),
    }
