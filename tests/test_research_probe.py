"""Loopback-only tests for the separate 0.1.11 research integration."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sys
import unittest

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research" / "custom_components"))
from monimoto_auth_research.probe import (  # noqa: E402
    COOLDOWN, LOGIN_URL, VERSION, ProbeGate, ProbeResult, probe, validate,
)

EMAIL = "test@example.invalid"
CLIENT = "fixture-independent"
SECRET = "fixture-secret"


class MemoryStore:
    def __init__(self, fail=False):
        self.data = None
        self.fail = fail

    async def async_load(self):
        return self.data

    async def async_save(self, data):
        if self.fail:
            raise OSError("fixture disk failure")
        self.data = dict(data)


class Loopback:
    def __init__(self, session, server):
        self.session = session
        self.server = server

    @property
    def headers(self):
        return self.session.headers

    def post(self, url, **kwargs):
        assert url == LOGIN_URL
        assert kwargs["ssl"] is True
        assert kwargs["expect100"] is False
        assert kwargs["allow_redirects"] is False
        return self.session.post(self.server.make_url("/auth/login"), **kwargs)


class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.observed = []
        self.status = 417
        self.body = {"error_localized": "Update the app to the latest version; fixture private data"}
        self.response_headers = {}
        app = web.Application()
        app.router.add_post("/auth/login", self.handle)
        self.server = TestServer(app, host="127.0.0.1")
        await self.server.start_server()
        self.session = aiohttp.ClientSession(trust_env=False)
        self.client = Loopback(self.session, self.server)

    async def asyncTearDown(self):
        await self.session.close()
        await self.server.close()

    async def handle(self, request):
        body = await request.json()
        self.observed.append({
            "ua": request.headers.get("User-Agent"),
            "accept": request.headers.get("Accept"),
            "mime": request.headers.get("Content-Type"),
            "expect": "Expect" in request.headers,
            "auth": request.headers.get("Authorization", "").startswith("Basic "),
            "fields": set(body),
            "version_in_body": "version" in body,
        })
        return web.json_response(self.body, status=self.status, headers=self.response_headers)

    async def run_profile(self, profile):
        return await probe(self.client, EMAIL, CLIENT, SECRET, profile)

    async def test_profiles_only_change_truthful_headers(self):
        results = [await self.run_profile(p) for p in ("baseline", "client_identity", "accept_json")]
        a, b, c = self.observed
        self.assertIn(f"monimoto_hassio-research/{VERSION}", b["ua"])
        self.assertEqual(a["ua"], c["ua"])
        self.assertEqual(a["accept"], b["accept"])
        self.assertEqual(c["accept"], "application/json")
        for request in self.observed:
            self.assertEqual(request["mime"], "application/json")
            self.assertFalse(request["expect"])
            self.assertFalse(request["version_in_body"])
            self.assertEqual(request["fields"], {"email", "firebase_user_id", "language", "phone"})
            self.assertTrue(request["auth"])
        self.assertTrue(all(x.status == 417 and x.category == "update_app_message" for x in results))
        self.assertNotIn("fixture private", repr(results))

    async def test_challenge_not_retained(self):
        self.status = 200
        self.body = {"uid": "fixture-user", "email_challenge": "fixture-challenge", "access_token": "fixture-token"}
        r = await self.run_profile("client_identity")
        self.assertEqual(r.category, "challenge_received")
        self.assertNotIn("fixture", repr(r))

    async def test_401_403_429(self):
        for status, cat in ((401,"unauthorized"), (403,"forbidden"), (429,"rate_limited")):
            self.status = status
            self.response_headers = {"Retry-After": "10800"}
            r = await self.run_profile("baseline")
            self.assertEqual((r.status, r.category, r.retry_after), (status, cat, 10800))
        self.assertEqual(len(self.observed), 3)

    async def test_oversized_response(self):
        self.body = {"error_localized": "x"*5000}
        self.assertEqual((await self.run_profile("client_identity")).category, "oversized")

    async def test_redirect_not_followed(self):
        self.status = 302
        self.response_headers = {"Location": "/auth/login"}
        r = await self.run_profile("baseline")
        self.assertEqual(r.category, "redirect_not_followed")
        self.assertEqual(len(self.observed), 1)

    async def test_inherited_headers_refused(self):
        self.session.headers["Expect"] = "100-continue"
        with self.assertRaisesRegex(ValueError, "inherited_headers"):
            await self.run_profile("baseline")
        self.assertEqual(self.observed, [])

    async def test_no_independent_credentials_no_request(self):
        with self.assertRaisesRegex(ValueError, "independent_credentials_required"):
            await probe(self.client, EMAIL, "", "", "client_identity")
        self.assertEqual(self.observed, [])


class GateTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_request_even_if_concurrent_and_restarted(self):
        s = MemoryStore()
        events = []
        async def run():
            events.append(True)
            self.assertEqual(s.data, {"next_allowed": 1000 + COOLDOWN})
            return ProbeResult("baseline", 417, "update_app_message")
        g = ProbeGate(s, clock=lambda: 1000)
        results = await asyncio.gather(g.run(run), g.run(run))
        self.assertEqual(sum(r is not None for r in results), 1)
        self.assertIsNone(await ProbeGate(s, clock=lambda: 1100).run(run))
        self.assertEqual(events, [True])

    async def test_long_retry_after_preserved(self):
        s = MemoryStore()
        async def run():
            return ProbeResult("baseline", 429, "rate_limited", 10800)
        await ProbeGate(s, clock=lambda: 1000).run(run)
        self.assertEqual(s.data, {"next_allowed": 11800})
        self.assertIsNone(await ProbeGate(s, clock=lambda: 11000).run(run))

    async def test_storage_failure_prevents_request(self):
        async def run():
            self.fail("network must not be attempted")
        with self.assertRaises(OSError):
            await ProbeGate(MemoryStore(fail=True)).run(run)

    async def test_corrupt_storage_fails_closed(self):
        s = MemoryStore()
        s.data = {"next_allowed": float("nan")}
        async def run():
            self.fail("network must not be attempted")
        with self.assertRaisesRegex(ValueError, "invalid_cooldown_storage"):
            await ProbeGate(s).run(run)


class MetadataTests(unittest.TestCase):
    def test_domain_and_translation_parity(self):
        d = ROOT / "research" / "custom_components" / "monimoto_auth_research"
        manifest = json.loads((d / "manifest.json").read_text())
        self.assertEqual(manifest["domain"], "monimoto_auth_research")
        self.assertEqual(manifest["version"], VERSION)
        def keys(x, prefix=""):
            if not isinstance(x, dict):
                return {prefix}
            return set().union(*(keys(v, prefix + "/" + k) for k,v in x.items()))
        reference = keys(json.loads((d/"strings.json").read_text()))
        for p in (d/"translations").glob("*.json"):
            self.assertEqual(reference, keys(json.loads(p.read_text())))

    def test_invalid_profiles_and_credentials(self):
        for args in ((EMAIL, CLIENT, SECRET, "unknown"), (EMAIL, "bad:id", SECRET, "baseline"),
                     (EMAIL, CLIENT, "bad\nsecret", "baseline")):
            with self.assertRaises(ValueError):
                validate(*args)
