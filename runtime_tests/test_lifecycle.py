"""HA lifecycle smoke test; all Monimoto HTTP uses synthetic responses."""
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.monimoto.const import DOMAIN


class Response:
    status = 200
    headers = {}

    def __init__(self, value):
        self.value = value

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return None

    async def json(self, **kwargs):
        return self.value


class OfflineSession:
    def __init__(self):
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append(("get", url))
        if url.endswith("/devices"):
            return Response([{"blename": "fixture-001", "mm_name": "Test Tracker",
                              "battery_percentage": 85, "device_status_label": "Armed"}])
        if url.endswith("/device/fixture-001/reports"):
            return Response([{"time": 1700000000, "message_text": "Fixture report"}])
        raise AssertionError("Unexpected route")

    def post(self, url, **kwargs):
        self.calls.append(("post", url))
        raise AssertionError("Unexpected POST")


@pytest.mark.asyncio
async def test_legacy_entry_setup_reload_and_registry(hass, enable_custom_integrations):
    session = OfflineSession()
    initial_data = {"email": "fixture@example.invalid", "poll_interval": 1800,
                    "token": {"access_token": "fixture-access", "refresh_token": "fixture-refresh",
                              "expires_at": (datetime.now(UTC) + timedelta(hours=2)).isoformat()}}
    entry = MockConfigEntry(domain=DOMAIN, title="Monimoto", version=1,
                            data=initial_data, options={"poll_interval": 1800},
                            unique_id="fixture@example.invalid")
    entry.add_to_hass(hass)
    with patch("custom_components.monimoto.async_get_clientsession", return_value=session):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        assert dict(entry.data) == initial_data
        registry = er.async_get(hass)
        before = {e.unique_id: e.entity_id for e in er.async_entries_for_config_entry(registry, entry.entry_id)}
        assert before
        battery_id = next(v for k, v in before.items() if k.endswith("_battery_percentage"))
        assert hass.states.get(battery_id).state == "85"
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        assert dict(entry.data) == initial_data
        assert dict(entry.options) == {"poll_interval": 1800}
        after = {e.unique_id: e.entity_id for e in er.async_entries_for_config_entry(registry, entry.entry_id)}
        assert before == after
        assert hass.states.get(battery_id).state == "85"
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
    assert [method for method, _ in session.calls] == ["get"] * 4


@pytest.mark.asyncio
async def test_authentication_rejection_survives_credential_edit_in_flow(hass, enable_custom_integrations):
    class RejectedResponse(Response):
        status = 417

    class RejectedSession:
        def __init__(self):
            self.calls = []
        def post(self, url, **kwargs):
            self.calls.append((url, kwargs))
            return RejectedResponse({})

    session = RejectedSession()
    with patch("custom_components.monimoto.config_flow.async_get_clientsession", return_value=session):
        flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        info = {"email": "fixture@example.invalid", "client_id": "fixture-client",
                "client_secret": "fixture-secret", "poll_interval": 1800}
        first = await hass.config_entries.flow.async_configure(flow["flow_id"], info)
        assert first["errors"]["base"] == "client_rejected"
        assert len(session.calls) == 1
        assert session.calls[0][1]["expect100"] is False
        second = await hass.config_entries.flow.async_configure(flow["flow_id"], {**info, "client_secret": "fixture-edited"})
        assert second["errors"]["base"] == "client_rejected"
        assert len(session.calls) == 1
        assert not hass.config_entries.async_entries(DOMAIN)
