import asyncio
from datetime import datetime, UTC, timedelta
from pathlib import Path
import sys
import types
import unittest

package = types.ModuleType("monimoto")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components/monimoto")]
sys.modules["monimoto"] = package

from monimoto.api import MonimotoApiClient, MonimotoApiError, MonimotoAuthError, TokenData
from monimoto.models import MonimotoDevice, MonimotoReport, newest_report, coordinates


class Response:
    def __init__(self, status, data, headers=None):
        self.status, self.data = status, data
        self.headers = headers or {}
    async def __aenter__(self):
        return self
    async def __aexit__(self, *exc):
        pass
    async def json(self, **kwargs):
        if isinstance(self.data, Exception):
            raise self.data
        return self.data


class Session:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []
    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return Response(*self.answers.pop(0))
    def get(self, url, **kwargs):
        return self.request("get", url, **kwargs)
    def post(self, url, **kwargs):
        return self.request("post", url, **kwargs)


def client(session, *, credentials=True, expired=False, **kwargs):
    c = MonimotoApiClient(session, email="test@example.invalid",
        client_id="test-id" if credentials else None,
        client_secret="test-secret" if credentials else None, **kwargs)
    c.set_token(TokenData("test-token", "test-refresh",
                         datetime.now(UTC) + timedelta(seconds=-10 if expired else 1000)))
    return c


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_credentials(self):
        s = Session()
        with self.assertRaisesRegex(MonimotoAuthError, "client_credentials_required"):
            await client(s, credentials=False).async_request_email_login()
        self.assertEqual(s.calls, [])

    async def test_legacy_read(self):
        s = Session((200, []))
        self.assertEqual(await client(s, credentials=False).async_get_devices(), [])
        self.assertEqual(len(s.calls), 1)
        self.assertTrue(s.calls[0][2]["ssl"])
        self.assertFalse(s.calls[0][2]["allow_redirects"])

    async def test_unsafe_host(self):
        with self.assertRaises(MonimotoAuthError):
            client(Session(), api_host="https://example.invalid")

    async def test_unsafe_ssl(self):
        with self.assertRaises(MonimotoAuthError):
            client(Session(), verify_ssl=False)

    async def test_417(self):
        s = Session((417, {"private": "do-not-export"}))
        with self.assertRaisesRegex(MonimotoAuthError, "^client_rejected$"):
            await client(s).async_request_email_login()
        self.assertEqual(len(s.calls), 1)

    async def test_403_no_retry(self):
        s = Session((403, {}))
        with self.assertRaisesRegex(MonimotoAuthError, "forbidden"):
            await client(s).async_get_devices()
        self.assertEqual(len(s.calls), 1)

    async def test_429_no_retry(self):
        s = Session((429, {}))
        with self.assertRaisesRegex(MonimotoApiError, "rate_limited"):
            await client(s).async_get_devices()
        self.assertEqual(len(s.calls), 1)

    async def test_rate_limit_blocks_subsequent_requests(self):
        s = Session((429, {}, {"Retry-After": "1800"}))
        c = client(s)
        for _ in range(2):
            with self.assertRaisesRegex(MonimotoApiError, "rate_limited"):
                await c.async_get_devices()
        self.assertEqual(len(s.calls), 1)
        self.assertGreaterEqual(c.diagnostics()["cooldown_seconds_remaining"], 1799)
        self.assertEqual(c.diagnostics()["last_request"]["result"], "cooldown")

    async def test_5xx_during_refresh_not_auth_failure(self):
        s = Session((503, {"private": "do-not-export"}))
        c = client(s, expired=True)
        try:
            await c.async_get_devices()
        except MonimotoAuthError:
            self.fail("Server outage must not start reauthentication")
        except MonimotoApiError as err:
            self.assertEqual(str(err), "http_503")
        else:
            self.fail("Expected error")
        self.assertEqual(c.diagnostics()["last_request"], {"stage": "refresh", "http_status": 503, "result": "http_error"})

    async def test_diagnostics_no_request_payload(self):
        c = client(Session((417, {"private": "do-not-export"})))
        with self.assertRaises(MonimotoAuthError):
            await c.async_request_email_login()
        self.assertEqual(c.diagnostics()["last_request"], {"stage": "login", "http_status": 417, "result": "client_rejected"})
        for value in ("test-token", "test-refresh", "test-secret", "test@example.invalid", "do-not-export"):
            self.assertNotIn(value, repr(c.diagnostics()))

    async def test_invalid_devices_not_empty_account(self):
        c = client(Session((200, {"private": "do-not-export"})))
        with self.assertRaisesRegex(MonimotoApiError, "invalid_payload"):
            await c.async_get_devices()
        self.assertEqual(c.diagnostics()["last_request"]["result"], "invalid_payload")

    async def test_missing_device_id_rejected(self):
        c = client(Session((200, [{}])))
        with self.assertRaisesRegex(MonimotoApiError, "invalid_payload"):
            await c.async_get_devices()

    async def test_invalid_reports_not_empty(self):
        c = client(Session((200, [None])))
        with self.assertRaisesRegex(MonimotoApiError, "invalid_payload"):
            await c.async_get_reports("fixture", from_unix=100)
        self.assertEqual(c.diagnostics()["last_request"]["stage"], "reports")

    async def test_client_credentials_required_no_request_diagnostics(self):
        c = client(Session(), credentials=False)
        with self.assertRaises(MonimotoAuthError):
            await c.async_request_email_login()
        self.assertEqual(c.diagnostics()["request_count"], 0)
        self.assertEqual(c.diagnostics()["last_request"]["result"], "client_credentials_required")

    async def test_retry_after_default(self):
        self.assertEqual(MonimotoApiClient._retry_delay("invalid"), 900)
        self.assertEqual(MonimotoApiClient._retry_delay("1"), 900)

    async def test_rotation_persist(self):
        s = Session((200, {"access_token": "new", "refresh_token": "rotated", "expires_in": 60}), (200, []))
        saved = []
        c = client(s, expired=True, on_token=saved.append)
        await c.async_get_devices()
        self.assertEqual(saved[0].refresh_token, "rotated")
        self.assertEqual(len(saved), 1)
        self.assertLess((c.token.expires_at-datetime.now(UTC)).total_seconds(), 61)

    async def test_omitted_refresh(self):
        s = Session((200, {"access_token": "new"}))
        c = client(s)
        await c.async_refresh_token()
        self.assertEqual(c.token.refresh_token, "test-refresh")

    async def test_401_retry_once(self):
        s = Session((401, {}), (200, {"access_token": "new"}), (401, {}))
        with self.assertRaises(MonimotoAuthError):
            await client(s).async_get_devices()
        self.assertEqual(len(s.calls), 3)

    async def test_post_disabled(self):
        s = Session()
        with self.assertRaisesRegex(MonimotoApiError, "commands_disabled"):
            await client(s).async_trigger_alarm("fixture")
        self.assertEqual(s.calls, [])

    async def test_post_never_replay(self):
        s = Session((401, {}))
        with self.assertRaises(MonimotoAuthError):
            await client(s, allow_commands=True).async_trigger_alarm("fixture")
        self.assertEqual(len(s.calls), 1)

    async def test_invalid_json(self):
        s = Session((200, ValueError("private")))
        with self.assertRaisesRegex(MonimotoApiError, "^request_failed$"):
            await client(s).async_get_devices()

    async def test_token_repr(self):
        self.assertNotIn("test-token", repr(client(Session()).token))
        self.assertNotIn("test-refresh", repr(client(Session()).token))

    async def test_refresh_singleflight(self):
        s = Session((200, {"access_token": "new"}))
        c = client(s)
        old = c.token
        await asyncio.gather(c.async_refresh_token(old), c.async_refresh_token(old))
        self.assertEqual(len(s.calls), 1)


class ModelTests(unittest.TestCase):
    def test_latest_timestamp(self):
        a,b = (MonimotoReport.from_api({"time": t}) for t in (100,200))
        self.assertIs(newest_report([a,b]), b)

    def test_null_coordinates(self):
        d = MonimotoDevice.from_api({"blename": "fixture", "last_known_location": None})
        self.assertEqual(coordinates(d), (None,None))

    def test_no_raw(self):
        d = MonimotoDevice.from_api({"blename": "fixture", "bt_aes_key": "test"})
        self.assertEqual(d.raw, {})
        self.assertEqual(MonimotoReport.from_api({"private": "test"}).raw, {})

    def test_partial_coordinate_no_mix(self):
        d = MonimotoDevice.from_api({"blename": "fixture", "last_known_location":
            {"location": {"gps": {"coordinates": {"latitude": 10, "longitude": 20}}}},
            "reports": [{"time": 100, "location": {"gps": {"coordinates": {"latitude": 30}}}}]})
        self.assertEqual(coordinates(d), (10,20))

    def test_invalid_timestamp(self):
        self.assertIsNone(MonimotoReport.from_api({"time": "oops"}).timestamp)


if __name__ == "__main__":
    unittest.main()
