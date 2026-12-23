from __future__ import annotations

from datetime import timedelta
import logging
import time

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from .models import newest_report
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import MonimotoApiClient, MonimotoApiError, MonimotoAuthError
from .const import CONF_POLL_INTERVAL, DOMAIN, DEFAULT_POLL_INTERVAL

_LOGGER = logging.getLogger(__name__)


class MonimotoCoordinator(DataUpdateCoordinator[dict[str, object]]):
    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: MonimotoApiClient,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=max(900, entry.options.get(
                    CONF_POLL_INTERVAL,
                    entry.data.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL),
                ))
            ),
        )
        self.entry = entry
        self.client = client

    async def _async_update_data(self) -> dict[str, object]:
        try:
            devices = await self.client.async_get_devices()
            enriched = {}
            for device in devices:
                previous = (self.data or {}).get(device.device_id)
                cached = previous.last_report if previous else None
                since = int(time.time()) - 7 * 86400
                if cached and cached.timestamp:
                    since = max(since, int(cached.timestamp.timestamp()) - 60)
                reports = await self.client.async_get_reports(device.blename, from_unix=since)
                device.last_report = newest_report([cached, device.last_report, *reports])
                enriched[device.device_id] = device
            return enriched
        except MonimotoAuthError as err:
            raise ConfigEntryAuthFailed(f"Monimoto authorization required: {err}") from None
        except MonimotoApiError as err:
            raise UpdateFailed(str(err)) from None
        except Exception:
            raise UpdateFailed("Unexpected Monimoto response") from None
