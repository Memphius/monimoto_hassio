"""Loopback-only HTTP transport tests for authentication.

Use the real aiohttp client against a synthetic server. The adapter rejects
all destinations/routes other than the fixed fixture mapping. These tests
exercise our client, not Monimoto's authentication or client policy.
"""
import json
import unittest
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer

from test_api import MonimotoApiClient, MonimotoAuthError, MonimotoApiError, TokenData
from monimoto.const import DEFAULT_API_HOST

ROUTES = {
    ("POST", "/auth/login"): "login",
    ("POST", "/auth/confirm"): "confirm",
    ("POST", "/auth/tokens"): "refresh",
    ("GET", "/devices"): "devices",
}
CHALLENGE = {"uid": "fixture-user", "email_challenge": "fixture-challenge"}
TOKEN = {"access_token": "fixture-new-access", "refresh_token": "fixture-new-refresh", "expires_in": 600}
REJECTION = {"error_localized": "Update the app to the latest version; fixture-private"}
FIXTURE_EMAIL = "owner@example.invalid"


class LoopbackSession:
    """Map reviewed requests to one in-process HTTP server, never the network host."""
    def __init__(self, session, server):
        self.session = session
        self.server = server

    @property
    def headers(self):
        return self.session.headers

    def request(self, method, url, **kwargs):
        parts = urlsplit(url)
        assert f"{parts.scheme}://{parts.netloc}" == DEFAULT_API_HOST
        assert (method, parts.path) in ROUTES and not parts.query and not parts.fragment
        assert kwargs["ssl"] is True
        assert kwargs["expect100"] is False
        assert kwargs["allow_redirects"] is False
        return self.session.request(method, self.server.make_url(parts.path), **kwargs)

    def post(self, url, **kwargs):
        return self.request("POST", url, **kwargs)

    def get(self, url, **kwargs):
        return self.request("GET", url, **kwargs)


class AuthTransportTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.responses = []
        self.events = []
        self.saved = []
        self.markers = []
        app = web.Application()
        for method, path in ROUTES:
            app.router.add_route(method, path, self.handle)
        self.server = TestServer(app, host="127.0.0.1")
        await self.server.start_server()
        self.session = aiohttp.ClientSession(trust_env=False)
        self.client = MonimotoApiClient(
            LoopbackSession(self.session, self.server),
            email=FIXTURE_EMAIL, client_id="fixture-independent-client",
            client_secret="fixture-not-a-real-secret",
            on_token=self.saved.append, on_refresh_pending=self.markers.append,
        )

    async def asyncTearDown(self):
        await self.session.close()
        await self.server.close()
        self.assertFalse(self.responses, "unexpected unconsumed fixture replies")
        self.assertTrue(all(not expect for _, _, expect in self.events))
        diagnostics = json.dumps(self.client.diagnostics())
        for private in (FIXTURE_EMAIL, "fixture-not-a-real-secret", "fixture-private", "fixture-new-access"):
            self.assertNotIn(private, diagnostics)

    async def handle(self, request):
        stage = ROUTES[(request.method, request.path)]
        if not self.responses:
            self.fail("unexpected additional request")
        expected, status, data, headers = self.responses.pop(0)
        self.assertEqual(stage, expected)
        self.events.append((stage, status, "Expect" in request.headers))
        # Consume the request without recording or printing its contents.
        await request.read()
        return web.json_response(data, status=status, headers=headers)

    def queue(self, *answers):
        for answer in answers:
            self.responses.append((*answer, {}) if len(answer) == 3 else answer)

    def old_token(self):
        token = TokenData("fixture-old-access", "fixture-old-refresh",
                          datetime.now(UTC) + timedelta(minutes=15))
        self.client.set_token(token)
        return token

    async def confirm(self, challenge):
        return await self.client.async_confirm_email_code(
            uid=challenge.uid, email_challenge=challenge.email_challenge,
            email_code="fixture-code",
        )

    async def test_complete_synthetic_login_and_empty_devices(self):
        self.queue(("login", 200, CHALLENGE), ("confirm", 200, TOKEN), ("devices", 200, []))
        ch = await self.client.async_request_email_login()
        self.assertIsNone(self.client.token)
        await self.confirm(ch)
        self.assertEqual(await self.client.async_get_devices(), [])
        self.assertEqual(len(self.saved), 1)
        self.assertEqual([x[:2] for x in self.events], [("login", 200), ("confirm", 200), ("devices", 200)])

    async def test_417_before_challenge_no_retry_legacy_read_unchanged(self):
        old = self.old_token()
        self.queue(("login", 417, REJECTION), ("devices", 200, []))
        for _ in range(2):
            with self.assertRaisesRegex(MonimotoAuthError, "client_rejected"):
                await self.client.async_request_email_login()
        self.assertEqual(await self.client.async_get_devices(), [])
        self.assertIs(self.client.token, old)
        self.assertEqual(self.saved, [])
        self.assertEqual(self.markers, [])
        self.assertEqual([x[:2] for x in self.events], [("login", 417), ("devices", 200)])
        self.assertEqual(self.client.diagnostics()["last_client_rejection"]["response_category"], "update_app_message")

    async def test_417_after_challenge_not_installed(self):
        self.queue(("login", 200, CHALLENGE), ("confirm", 417, REJECTION))
        ch = await self.client.async_request_email_login()
        for _ in range(2):
            with self.assertRaisesRegex(MonimotoAuthError, "client_rejected"):
                await self.confirm(ch)
        self.assertIsNone(self.client.token)
        self.assertEqual(self.saved, [])
        self.assertEqual([x[:2] for x in self.events], [("login", 200), ("confirm", 417)])

    async def test_rejected_refresh_preserves_legacy_token(self):
        old = self.old_token()
        self.queue(("refresh", 417, REJECTION), ("devices", 200, []))
        for _ in range(2):
            with self.assertRaisesRegex(MonimotoAuthError, "client_rejected"):
                await self.client.async_refresh_token()
        self.assertEqual(await self.client.async_get_devices(), [])
        self.assertIs(self.client.token, old)
        self.assertEqual(self.saved, [])
        self.assertEqual(self.markers, [True, False])
        self.assertEqual([x[:2] for x in self.events], [("refresh", 417), ("devices", 200)])

    async def test_successful_refresh_once_and_read(self):
        self.old_token()
        self.queue(("refresh", 200, TOKEN), ("devices", 200, []))
        await self.client.async_refresh_token()
        self.assertEqual(await self.client.async_get_devices(), [])
        self.assertEqual(self.client.token.access_token, TOKEN["access_token"])
        self.assertEqual(len(self.saved), 1)
        self.assertEqual([x[:2] for x in self.events], [("refresh", 200), ("devices", 200)])

    async def test_rate_limit_logged_no_retry(self):
        self.queue(("login", 429, {}, {"Retry-After": "10800"}))
        for _ in range(2):
            with self.assertRaisesRegex(MonimotoApiError, "rate_limited"):
                await self.client.async_request_email_login()
        self.assertGreaterEqual(self.client.diagnostics()["authentication_cooldown_seconds_remaining"], 10799)
        self.assertEqual(len(self.events), 1)
        self.assertEqual(self.saved, [])
