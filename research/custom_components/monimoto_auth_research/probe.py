"""Independent, single-request login probe.

No embedded credentials, app impersonation, token confirmation, refresh,
device reads or commands. The response is summarized without retaining values.
"""
from __future__ import annotations

import asyncio
import base64
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
import json
import math
import time

import aiohttp

DOMAIN = "monimoto_auth_research"
VERSION = "0.1.11"
LOGIN_URL = "https://octopus-lb.monimoto.com/auth/login"
PROFILES = ("baseline", "client_identity", "accept_json")
COOLDOWN = 7200
BODY_LIMIT = 4096


@dataclass(frozen=True)
class ProbeResult:
    profile: str
    status: int | None
    category: str
    retry_after: int = 0


def validate(email: str, client_id: str, client_secret: str, profile: str) -> None:
    if profile not in PROFILES:
        raise ValueError("invalid_profile")
    if len(email) > 254 or "@" not in email or any(c.isspace() for c in email):
        raise ValueError("invalid_email")
    if not client_id or not client_secret or ":" in client_id:
        raise ValueError("independent_credentials_required")
    if any(not 33 <= ord(c) <= 126 for c in client_id + client_secret):
        raise ValueError("invalid_credentials_format")


def headers_for(profile: str, client_id: str, client_secret: str) -> dict[str, str]:
    # The identifier represents this independent research client, never a
    # vendor mobile app. The Basic credentials must have been issued to it.
    encoded = base64.b64encode(f"{client_id}:{client_secret}".encode("ascii")).decode("ascii")
    headers = {"Authorization": f"Basic {encoded}"}
    if profile == "client_identity":
        headers["User-Agent"] = f"monimoto_hassio-research/{VERSION} (Home Assistant)"
    elif profile == "accept_json":
        headers["Accept"] = "application/json"
        headers["Content-Type"] = "application/json"
    return headers


def retry_after(value: str | None) -> int:
    if not value:
        return 0
    try:
        if value.strip().isascii() and value.strip().isdigit():
            return min(2**31 - 1, max(0, int(value)))
        date = parsedate_to_datetime(value)
        if date.tzinfo is None:
            date = date.replace(tzinfo=UTC)
        return max(0, math.ceil((date - datetime.now(UTC)).total_seconds()))
    except (ValueError, TypeError, OverflowError):
        return 0


async def classify(response) -> str:
    status = response.status
    if 300 <= status < 400:
        return "redirect_not_followed"
    if status in (401, 403, 429):
        return {401: "unauthorized", 403: "forbidden", 429: "rate_limited"}[status]
    if not (200 <= status < 300 or status == 417):
        return "http_error"
    if response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
        return "non_json"
    body = bytearray()
    async for chunk in response.content.iter_chunked(1024):
        body.extend(chunk)
        if len(body) > BODY_LIMIT:
            return "oversized"
    try:
        data = json.loads(body)
    except (ValueError, UnicodeError):
        return "invalid_json"
    if not isinstance(data, dict):
        return "unexpected_json"
    if status == 417:
        message = data.get("error_localized")
        return ("update_app_message"
                if isinstance(message, str) and "update the app to the latest version" in message.casefold()
                else "client_rejected")
    # Only check whether a challenge is present; never expose or store it.
    return ("challenge_received"
            if isinstance(data.get("uid"), str) and bool(data["uid"])
            and isinstance(data.get("email_challenge"), str) and bool(data["email_challenge"])
            else "no_challenge")


async def probe(session, email: str, client_id: str, client_secret: str, profile: str) -> ProbeResult:
    validate(email, client_id, client_secret, profile)
    if getattr(session, "headers", {}):
        # A session with inherited headers might contain a secret or an
        # unexpected Expect or client identity; only a fresh session is valid.
        raise ValueError("inherited_headers")
    status = None
    delay = 0
    try:
        async with session.post(
            LOGIN_URL,
            json={"email": email, "firebase_user_id": None, "language": "en", "phone": None},
            headers=headers_for(profile, client_id, client_secret),
            ssl=True, allow_redirects=False, expect100=False,
            timeout=aiohttp.ClientTimeout(total=30),
        ) as response:
            status = response.status
            delay = retry_after(response.headers.get("Retry-After"))
            return ProbeResult(profile, status, await classify(response), delay)
    except (aiohttp.ClientError, TimeoutError, ValueError):
        return ProbeResult(profile, status, "transport_or_response_error", delay)


class ProbeGate:
    """Reserve a global cooldown before network, even across flow/restart."""
    def __init__(self, store, clock=time.time):
        self.store = store
        self.clock = clock
        self.lock = asyncio.Lock()

    async def run(self, operation):
        async with self.lock:
            data = await self.store.async_load()
            if data is not None and (not isinstance(data, dict) or set(data) != {"next_allowed"}
                    or type(data["next_allowed"]) not in (int, float)
                    or not 0 <= data["next_allowed"] <= 10**12
                    or not math.isfinite(data["next_allowed"])):
                raise ValueError("invalid_cooldown_storage")
            now = self.clock()
            if data and data["next_allowed"] > now:
                return None
            # Reserve before any request; a failure to persist prevents it.
            end = now + COOLDOWN
            await self.store.async_save({"next_allowed": end})
            result = await operation()
            if result.retry_after > COOLDOWN:
                await self.store.async_save({"next_allowed": max(end, self.clock() + result.retry_after)})
            return result
