import asyncio
from datetime import datetime, UTC, timedelta
from pathlib import Path
import sys
import types
import unittest

package = types.ModuleType("monimoto")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components/monimoto")]
sys.modules["monimoto"] = package

from monimoto.api import AuthenticationGuard, MonimotoApiClient, MonimotoApiError, MonimotoAuthError, TokenData
from monimoto.route_policy import is_allowed_request
from monimoto.models import MonimotoDevice, MonimotoReport, newest_report, coordinates, latest_gps_fix, gps_fix_time


class Response:
    def __init__(self, status, data, headers=None):
        self.status, self.data = status, data
        self.headers = headers or {}
    async def __aenter__(self):
        return self
    async def __aexit__(self, *exc):
        pass
    async def json(self, **kwargs):
        if isinstance(self.data, BaseException):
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

    async def test_legacy_config_load_read_no_refresh_no_write(self):
        token = {"access_token": "fixture-access", "refresh_token": "fixture-refresh",
                 "expires_at": (datetime.now(UTC) + timedelta(hours=2)).isoformat()}
        saved = []
        session = Session((200, []))
        c = client(session, credentials=False, on_token=saved.append)
        c.set_token(TokenData.from_storage_dict(token))
        await c.async_get_devices()
        self.assertEqual(c.token.as_storage_dict(), token)
        self.assertEqual(saved, [])
        self.assertEqual([x[0] for x in session.calls], ["get"])

    async def test_expired_legacy_config_not_overwritten(self):
        saved = []
        s = Session()
        c = client(s, credentials=False, expired=True, on_token=saved.append)
        before = c.token.as_storage_dict()
        with self.assertRaisesRegex(MonimotoAuthError, "client_credentials_required"):
            await c.async_get_devices()
        self.assertEqual(c.token.as_storage_dict(), before)
        self.assertEqual(s.calls, [])
        self.assertEqual(saved, [])

    async def test_failed_refresh_leaves_stored_token_unchanged(self):
        for status in (401, 403, 417, 429, 503):
            with self.subTest(status=status):
                writes = []
                session = Session((status, {}))
                c = client(session, expired=True, on_token=writes.append)
                before = c.token.as_storage_dict()
                with self.assertRaises(MonimotoApiError):
                    await c.async_get_devices()
                self.assertEqual(c.token.as_storage_dict(), before)
                self.assertEqual(writes, [])
                self.assertEqual(len(session.calls), 1)

    async def test_malformed_refresh_response_leaves_token_unchanged(self):
        writes = []
        c = client(Session((200, {"refresh_token": "bad-fixture"})), expired=True, on_token=writes.append)
        before = c.token.as_storage_dict()
        with self.assertRaises(MonimotoAuthError):
            await c.async_get_devices()
        self.assertEqual(c.token.as_storage_dict(), before)
        self.assertEqual(writes, [])

    async def test_rotated_token_survives_restart(self):
        import json
        stored = {}
        def save(token):
            stored["token"] = json.dumps(token.as_storage_dict())
        c = client(Session((200, {"access_token": "new", "refresh_token": "rotated", "expires_in": 600}),
                           (200, [])), expired=True, on_token=save)
        await c.async_get_devices()
        self.assertEqual(c.diagnostics()["refresh_result"], "ok")
        self.assertIsNotNone(c.diagnostics()["last_refresh_success_at"])
        s2 = Session((200, []))
        restarted = client(s2, credentials=False)
        restarted.set_token(TokenData.from_storage_dict(json.loads(stored["token"])))
        self.assertEqual(restarted.token.refresh_token, "rotated")
        await restarted.async_get_devices()
        self.assertEqual(len(s2.calls), 1)
        self.assertEqual(s2.calls[0][2]["headers"]["Authorization"], "Bearer new")

    async def test_failed_local_save_does_not_repeat_network_rotation(self):
        attempts = []
        def save(token):
            attempts.append(token.refresh_token)
            if len(attempts) == 1:
                raise OSError("fixture disk failure")
        s = Session((200, {"access_token": "new", "refresh_token": "rotated", "expires_in": 600}), (200, []))
        c = client(s, expired=True, on_token=save)
        with self.assertRaisesRegex(MonimotoApiError, "token_storage_failed"):
            await c.async_get_devices()
        self.assertEqual(len(s.calls), 1)
        self.assertEqual(c.token.refresh_token, "rotated")
        await c.async_get_devices()
        self.assertEqual(attempts, ["rotated", "rotated"])
        self.assertEqual([call[0] for call in s.calls], ["post", "get"])
        self.assertEqual(c.diagnostics()["refresh_result"], "ok")

    async def test_unreviewed_routes_never_sent(self):
        for method, path, stage in (
            ("delete", "/device/fixture/reports/location", "reports"),
            ("post", "/device/fixture/photo", "command"),
            ("get", "/device/fixture/check", "reports"),
            ("get", "/devices/config", "devices"),
            ("post", "/app", "login"),
            ("get", "/device/fixture/location/sharing", "reports"),
        ):
            with self.subTest(path=path):
                s = Session()
                c = client(s, allow_commands=True)
                with self.assertRaisesRegex(MonimotoApiError, "route_not_allowed"):
                    await c._request(method, path, stage=stage)
                self.assertEqual(s.calls, [])
                self.assertEqual(c.diagnostics()["last_request"]["stage"], "policy")

    async def test_refresh_network_failure_not_replayed(self):
        for status, response in ((503, {}), (200, ValueError("private")), (200, {})):
            with self.subTest(status=status):
                s = Session((status, response))
                c = client(s, expired=True)
                before = c.token.as_storage_dict()
                with self.assertRaises(MonimotoApiError):
                    await c.async_get_devices()
                self.assertTrue(c.diagnostics()["refresh_outcome_unknown"])
                with self.assertRaisesRegex(MonimotoApiError, "previous_refresh_outcome_unknown"):
                    await c.async_get_devices()
                self.assertEqual(c.token.as_storage_dict(), before)
                self.assertEqual(len(s.calls), 1)

    async def test_cancelled_refresh_not_replayed(self):
        s = Session((200, asyncio.CancelledError()))
        c = client(s, expired=True)
        with self.assertRaises(asyncio.CancelledError):
            await c.async_get_devices()
        with self.assertRaisesRegex(MonimotoApiError, "previous_refresh_outcome_unknown"):
            await c.async_get_devices()
        self.assertEqual(len(s.calls), 1)

    async def test_417_diagnostic_survives_later_success(self):
        s = Session((417, {"private": "do-not-export"}), (200, []))
        c = client(s)
        with self.assertRaises(MonimotoAuthError):
            await c.async_request_email_login()
        await c.async_get_devices()
        d = c.diagnostics()
        self.assertEqual(d["last_client_rejection"]["stage"], "login")
        self.assertEqual(d["last_client_rejection"]["http_status"], 417)
        self.assertEqual(d["stage_history"]["devices"]["result"], "ok")
        self.assertNotIn("do-not-export", str(d))
        self.assertNotIn("test-token", str(d))

    async def test_rate_limit_during_refresh_not_marked_ambiguous(self):
        c = client(Session((429, {})), expired=True)
        with self.assertRaises(MonimotoApiError):
            await c.async_get_devices()
        self.assertFalse(c.diagnostics()["refresh_outcome_unknown"])

    async def test_persist_pending_before_request_and_restart_no_replay(self):
        stored = {"pending": False}
        def mark(pending):
            stored["pending"] = pending
        def save(token):
            stored.update(token=token.as_storage_dict(), pending=False)
        s = Session((503, {}))
        c = client(s, expired=True, on_token=save, on_refresh_pending=mark)
        stored["token"] = c.token.as_storage_dict()
        original = s.request
        def request(*args, **kwargs):
            self.assertTrue(stored["pending"])
            return original(*args, **kwargs)
        s.request = request
        with self.assertRaises(MonimotoApiError):
            await c.async_get_devices()
        self.assertTrue(stored["pending"])
        restarted = client(Session(), on_token=save, on_refresh_pending=mark)
        restarted.set_token(TokenData.from_storage_dict(stored["token"]),
                            refresh_pending=stored["pending"])
        with self.assertRaisesRegex(MonimotoApiError, "previous_refresh_outcome_unknown"):
            await restarted.async_get_devices()
        self.assertEqual(restarted.diagnostics()["request_count"], 0)

    async def test_successful_rotation_clears_marker_with_token(self):
        writes = []
        def save(token):
            writes.append(("token_and_clear", token.refresh_token))
        c = client(Session((200, {"access_token": "new", "refresh_token": "rotated"}),
                           (200, [])), expired=True, on_token=save,
                   on_refresh_pending=lambda pending: writes.append(("marker", pending)))
        await c.async_get_devices()
        self.assertEqual(writes, [("marker", True), ("token_and_clear", "rotated")])
        self.assertFalse(c.diagnostics()["refresh_outcome_unknown"])

    async def test_marker_write_failure_prevents_network(self):
        def mark(pending):
            raise OSError("fixture")
        s = Session()
        c = client(s, expired=True, on_token=lambda t: None, on_refresh_pending=mark)
        with self.assertRaisesRegex(MonimotoApiError, "refresh_marker_storage_failed"):
            await c.async_get_devices()
        self.assertEqual(s.calls, [])
        self.assertTrue(c.diagnostics()["refresh_outcome_unknown"])

    async def test_rejected_refresh_clears_marker(self):
        for status in (400, 401, 403, 417, 422, 429):
            marks = []
            c = client(Session((status, {})), expired=True, on_token=lambda t: None,
                       on_refresh_pending=marks.append)
            with self.assertRaises(MonimotoApiError):
                await c.async_get_devices()
            self.assertEqual(marks, [True, False])
            self.assertFalse(c.diagnostics()["refresh_outcome_unknown"])

    async def test_no_marker_for_missing_credentials(self):
        marks = []
        c = client(Session(), credentials=False, expired=True,
                   on_token=lambda t: None, on_refresh_pending=marks.append)
        with self.assertRaises(MonimotoAuthError):
            await c.async_get_devices()
        self.assertEqual(marks, [])

    async def test_marker_allows_unexpired_access_token_read(self):
        s = Session((200, []))
        c = client(s, credentials=False)
        c.set_token(c.token, refresh_pending=True)
        await c.async_get_devices()
        self.assertEqual([x[0] for x in s.calls], ["get"])
        self.assertTrue(c.diagnostics()["refresh_outcome_unknown"])


class AuthenticationDiagnosticsTests(unittest.IsolatedAsyncioTestCase):
    async def test_417_blocks_new_authentication_not_existing_bearer_read(self):
        session = Session((417, {}), (200, []))
        c = client(session)
        with self.assertRaisesRegex(MonimotoAuthError, "client_rejected"):
            await c.async_request_email_login()
        for attempt in range(2):
            with self.assertRaisesRegex(MonimotoAuthError, "client_rejected"):
                await c.async_request_email_login()
        self.assertEqual(len(session.calls), 1)
        self.assertGreaterEqual(c.diagnostics()["authentication_cooldown_seconds_remaining"], 7199)
        self.assertEqual(c.diagnostics()["last_request"]["result"], "client_rejection_cooldown")
        self.assertEqual(c.diagnostics()["last_client_rejection"]["http_status"], 417)
        self.assertEqual(await c.async_get_devices(), [])
        self.assertEqual(len(session.calls), 2)
        self.assertTrue(all(call[2]["expect100"] is False for call in session.calls))
        self.assertFalse(c.diagnostics()["expect100_enabled"])

    async def test_replacing_client_in_same_flow_does_not_clear_guard(self):
        guard = AuthenticationGuard()
        first = client(Session((417, {})), auth_guard=guard)
        with self.assertRaises(MonimotoAuthError):
            await first.async_request_email_login()
        second = client(Session(), auth_guard=guard)
        with self.assertRaisesRegex(MonimotoAuthError, "client_rejected"):
            await second.async_request_email_login()
        self.assertEqual(second.diagnostics()["request_count"], 0)

    async def test_rate_limit_survives_replacing_client_in_same_flow(self):
        guard = AuthenticationGuard()
        first = client(Session((429, {}, {"Retry-After": "10800"})), auth_guard=guard)
        with self.assertRaisesRegex(MonimotoApiError, "rate_limited"):
            await first.async_request_email_login()
        second = client(Session(), auth_guard=guard)
        with self.assertRaisesRegex(MonimotoApiError, "rate_limited"):
            await second.async_request_email_login()
        self.assertGreaterEqual(second.diagnostics()["authentication_cooldown_seconds_remaining"], 10799)
        self.assertEqual(second.diagnostics()["request_count"], 0)

    async def test_rejected_refresh_cooldown_writes_no_second_marker(self):
        marks = []
        session = Session((417, {}))
        c = client(session, expired=True, on_token=lambda t: None, on_refresh_pending=marks.append)
        for _ in range(2):
            with self.assertRaisesRegex(MonimotoAuthError, "client_rejected"):
                await c.async_get_devices()
        self.assertEqual(marks, [True, False])
        self.assertEqual(len(session.calls), 1)
        self.assertFalse(c.diagnostics()["refresh_outcome_unknown"])

    async def test_inherited_expect_header_refused_before_network_or_refresh_marker(self):
        session = Session()
        session.headers = {"eXpEcT": "100-continue"}
        marks = []
        c = client(session, expired=True, on_token=lambda t: None, on_refresh_pending=marks.append)
        with self.assertRaisesRegex(MonimotoApiError, "unexpected_expect_header"):
            await c.async_get_devices()
        self.assertEqual(session.calls, [])
        self.assertEqual(marks, [])
        self.assertEqual(c.diagnostics()["request_count"], 0)

    async def test_known_417_message_only_categorical_diagnostics(self):
        import json
        class Body:
            def __init__(self, value):
                self.value = value
            async def iter_chunked(self, size):
                for i in range(0, len(self.value), size):
                    yield self.value[i:i+size]
        for data, expected in (
            ({"error_localized": "Update the app to the latest version; fixture-private-email"}, "update_app_message"),
            ({"error": "fixture-private-email"}, "other_json"),
            ({"error": "x"*9000}, "oversized"),
        ):
            with self.subTest(category=expected):
                response = Response(417, {}, {"Content-Type": "application/json"})
                response.content = Body(json.dumps(data).encode())
                s = Session()
                s.post = lambda *a, **k: response
                c = client(s)
                with self.assertRaisesRegex(MonimotoAuthError, "client_rejected"):
                    await c.async_request_email_login()
                self.assertEqual(c.diagnostics()["last_client_rejection"]["response_category"], expected)
                self.assertNotIn("fixture-private-email", repr(c.diagnostics()))

    async def test_guard_expiry_allows_explicit_new_attempt(self):
        guard = AuthenticationGuard()
        guard.block(1, "client_rejected")
        guard.until = 0
        s = Session((200, {"uid": "fixture", "email_challenge": "fixture-code"}))
        c = client(s, auth_guard=guard)
        await c.async_request_email_login()
        self.assertEqual(len(s.calls), 1)



class RoutePolicyTests(unittest.TestCase):
    def test_existing_read_and_auth_routes(self):
        for method, path, stage in (
            ("post", "/auth/login", "login"),
            ("post", "/auth/confirm", "confirm"),
            ("post", "/auth/tokens", "refresh"),
            ("get", "/devices", "devices"),
            ("get", "/device/fixture-1/reports", "reports"),
        ):
            self.assertTrue(is_allowed_request(method, path, stage, allow_commands=False))

    def test_path_escape_rejected(self):
        for name in ("..", "%2E%2E", "%2F", "%5c", "%00", "%252F", "unescaped?x"):
            self.assertFalse(is_allowed_request("get", f"/device/{name}/reports", "reports", allow_commands=False))

    def test_existing_commands_require_opt_in(self):
        for action in ("track", "snooze", "alarm"):
            path = f"/device/fixture/{action}"
            self.assertFalse(is_allowed_request("post", path, "command", allow_commands=False))
            self.assertTrue(is_allowed_request("post", path, "command", allow_commands=True))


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

    def test_invalid_coordinate_pairs(self):
        for lat, lon in ((91, 0), (0, 181), (float("nan"), 0), (True, 1), ("1", 2)):
            d = MonimotoDevice.from_api({"blename": "fixture", "last_known_location":
                {"location": {"gps": {"coordinates": {"latitude": lat, "longitude": lon}}}}})
            self.assertEqual(coordinates(d), (None, None))

    def test_new_status_does_not_discard_older_gps(self):
        d = MonimotoDevice.from_api({"blename":"fixture", "reports":[
            {"time":100,"location":{"gps":{"coordinates":{"latitude":10,"longitude":20}}}},
            {"time":200,"message_text":"armed"}]})
        self.assertEqual(coordinates(d),(10,20))
        self.assertEqual(gps_fix_time(d).timestamp(),100)
        self.assertEqual(d.last_report.timestamp.timestamp(),200)

    def test_newer_non_gps_location_does_not_hide_report_gps(self):
        d = MonimotoDevice.from_api({"blename":"fixture",
            "last_known_location":{"updated_at":"2020-01-01T00:00:00Z"},
            "reports":[{"time":100,"location":{"gps":{"coordinates":{"latitude":10,"longitude":20}}}}]})
        self.assertEqual(coordinates(d),(10,20))
        self.assertEqual(gps_fix_time(d).timestamp(),100)

    def test_previous_gps_retained_not_retimestamped(self):
        d = MonimotoDevice.from_api({"blename":"fixture","reports":[{"time":200}]})
        old = (10, 20, datetime.fromtimestamp(100, UTC))
        d.gps_fix = latest_gps_fix(d, previous=old)
        self.assertEqual(d.gps_fix, old)


if __name__ == "__main__":
    unittest.main()
