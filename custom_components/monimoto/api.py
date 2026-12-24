from __future__ import annotations

import asyncio
import math
import json
import time
from email.utils import parsedate_to_datetime
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote

import aiohttp

from .const import (
    DEFAULT_API_HOST, ENDPOINT_ALARM_TMPL, ENDPOINT_AUTH_CONFIRM,
    ENDPOINT_AUTH_LOGIN, ENDPOINT_AUTH_TOKENS, ENDPOINT_DEVICES,
    ENDPOINT_REPORTS_TMPL, ENDPOINT_SNOOZE_TMPL, ENDPOINT_TRACK_TMPL,
)
from .models import MonimotoDevice, MonimotoReport
from .route_policy import is_allowed_request


class MonimotoApiError(Exception):
    """Sanitized API failure."""


class MonimotoRateLimitError(MonimotoApiError):
    """Server requested a pause; never retry inside this request."""


class MonimotoAuthError(MonimotoApiError):
    """Authentication failure."""


@dataclass(slots=True)
class AuthenticationGuard:
    """Bound repeated authentication attempts within the current client/flow."""
    until: float = 0.0
    reason: str | None = None

    def block(self, seconds: int, reason: str) -> None:
        until = time.monotonic() + seconds
        if until >= self.until:
            self.until, self.reason = until, reason

    @property
    def remaining(self) -> int:
        return max(0, math.ceil(self.until - time.monotonic()))

    def check(self) -> None:
        if self.remaining:
            if self.reason == "client_rejected":
                raise MonimotoAuthError("client_rejected")
            raise MonimotoRateLimitError("rate_limited")


async def _classify_client_rejection(response) -> str:
    """Recognize a known vendor message, never retain response text or fields."""
    mime = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
    if mime != "application/json" or not hasattr(response, "content"):
        return "not_json_or_unavailable"
    try:
        # Keep the error-body inspection bounded even when content length is absent.
        body = bytearray()
        async for part in response.content.iter_chunked(1024):
            body.extend(part)
            if len(body) > 4096:
                return "oversized"
        data = json.loads(body)
    except (ValueError, UnicodeError, aiohttp.ClientError, TimeoutError):
        return "not_json_or_unavailable"
    if not isinstance(data, dict):
        return "other_json"
    message = data.get("error_localized")
    if isinstance(message, str) and "update the app to the latest version" in message.casefold():
        return "update_app_message"
    return "other_json"


@dataclass(slots=True)
class LoginChallenge:
    uid: str = field(repr=False)
    email_challenge: str | None = field(repr=False)
    sms_challenge: str | None = field(repr=False)


@dataclass(slots=True)
class TokenData:
    access_token: str = field(repr=False)
    refresh_token: str | None = field(repr=False)
    expires_at: datetime

    @classmethod
    def from_confirm_response(cls, data: dict[str, Any]) -> TokenData:
        try:
            token = data["access_token"]
            refresh = data.get("refresh_token")
            if not isinstance(token, str) or not token:
                raise ValueError
            if refresh is not None and not isinstance(refresh, str):
                raise ValueError
            ttl = data.get("expires_in", 27000)
            if not isinstance(ttl, (int, float)) or not 0 < ttl <= 86400 * 30:
                raise ValueError
            return cls(token, refresh, datetime.now(UTC) + timedelta(seconds=ttl))
        except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
            raise MonimotoAuthError("invalid_token_response") from None

    from_refresh_response = from_confirm_response

    def as_storage_dict(self) -> dict[str, Any]:
        return {"access_token": self.access_token, "refresh_token": self.refresh_token,
                "expires_at": self.expires_at.isoformat()}

    @classmethod
    def from_storage_dict(cls, data: dict[str, Any]) -> TokenData:
        token = cls.from_confirm_response(data)
        expires_at = datetime.fromisoformat(data["expires_at"])
        token.expires_at = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=UTC)
        return token


class MonimotoApiClient:
    def __init__(self, session, *, email, api_host=DEFAULT_API_HOST, verify_ssl=True,
                 client_id=None, client_secret=None, on_token=None, on_refresh_pending=None,
                 allow_commands=False, auth_guard=None):
        if api_host.rstrip("/") != DEFAULT_API_HOST or verify_ssl is not True:
            raise MonimotoAuthError("unsafe_configuration")
        self._session = session
        self._email = email.strip().lower()
        self._api_host = DEFAULT_API_HOST
        self._client_id = client_id
        self._client_secret = client_secret
        self._on_token = on_token
        if on_refresh_pending is not None and on_token is None:
            raise ValueError("refresh marker requires token storage callback")
        self._on_refresh_pending = on_refresh_pending
        self._allow_commands = allow_commands
        self._token = None
        self._refresh_lock = asyncio.Lock()
        self._cooldown_until = 0.0
        self._auth_guard = auth_guard if auth_guard is not None else AuthenticationGuard()
        self._last_request = {"stage": None, "http_status": None, "result": "not_attempted"}
        self._request_count = 0
        self._last_refresh_success_at = None
        self._refresh_result = "not_attempted"
        self._token_needs_save = False
        self._refresh_outcome_unknown = False
        self._last_client_rejection = None
        self._stage_history = {}

    def diagnostics(self):
        return {
            "last_request": dict(self._last_request),
            "request_count": self._request_count,
            "cooldown_seconds_remaining": max(0, math.ceil(self._cooldown_until - time.monotonic())),
            "authentication_cooldown_seconds_remaining": self._auth_guard.remaining,
            "authentication_cooldown_reason": self._auth_guard.reason if self._auth_guard.remaining else None,
            "expect100_enabled": False,
            "client_credentials_present": bool(self._client_id and self._client_secret),
            "refresh_token_present": bool(self._token and self._token.refresh_token),
            "last_refresh_success_at": self._last_refresh_success_at,
            "refresh_result": self._refresh_result,
            "refresh_outcome_unknown": self._refresh_outcome_unknown,
            "last_client_rejection": (dict(self._last_client_rejection) if self._last_client_rejection else None),
            "stage_history": {stage: dict(event) for stage, event in self._stage_history.items()},
        }

    def _record(self, stage, status, result):
        self._last_request = {"stage": stage, "http_status": status, "result": result}
        event = {"http_status": status, "result": result, "at": datetime.now(UTC).isoformat()}
        self._stage_history[stage] = event
        if status == 417:
            self._last_client_rejection = {"stage": stage, **event}

    @staticmethod
    def _retry_delay(value):
        try:
            if value and str(value).strip().isdigit():
                return max(900, int(value))
            if value:
                date = parsedate_to_datetime(value)
                if date.tzinfo is None:
                    date = date.replace(tzinfo=UTC)
                return max(900, math.ceil((date - datetime.now(UTC)).total_seconds()))
        except (ValueError, TypeError, OverflowError):
            pass
        return 900

    @property
    def token(self):
        return self._token

    def set_token(self, token, *, refresh_pending=False):
        self._token = token
        self._token_needs_save = False
        self._refresh_outcome_unknown = refresh_pending is not False

    def _save_token(self, token):
        self._token = token
        self._token_needs_save = bool(self._on_token)
        self._persist_pending_token()
        self._refresh_outcome_unknown = False
        return token

    def _persist_pending_token(self):
        if self._token_needs_save:
            try:
                self._on_token(self._token)
            except Exception:
                raise MonimotoApiError("token_storage_failed") from None
            self._token_needs_save = False
            self._refresh_outcome_unknown = False
            if self._refresh_result == "storage_failed":
                self._refresh_result = "ok"
                self._last_refresh_success_at = datetime.now(UTC).isoformat()

    def _basic_auth(self, stage):
        if not self._client_id or not self._client_secret:
            self._record(stage, None, "client_credentials_required")
            raise MonimotoAuthError("client_credentials_required")
        return aiohttp.BasicAuth(self._client_id, self._client_secret)

    def _bearer_headers(self):
        if not self._token:
            raise MonimotoAuthError("not_authenticated")
        return {"Authorization": f"Bearer {self._token.access_token}",
                "Accept": "application/json", "Accept-Language": "en"}

    def _check_auth_guard(self, stage):
        try:
            self._auth_guard.check()
        except MonimotoAuthError:
            self._record(stage, None, "client_rejection_cooldown")
            raise
        except MonimotoRateLimitError:
            self._record(stage, None, "cooldown")
            raise

    def _check_expect_header(self, stage, headers=None):
        # The integration neither requests 100 Continue nor accepts an
        # inherited Expect header. Do not silently change a shared session.
        for mapping in (getattr(self._session, "headers", {}), headers or {}):
            if any(str(key).lower() == "expect" for key in mapping):
                self._record(stage, None, "unexpected_expect_header")
                raise MonimotoApiError("unexpected_expect_header")

    async def _request(self, method, path, *, stage, auth_request=False, **kwargs):
        if not is_allowed_request(method, path, stage, allow_commands=self._allow_commands):
            # Do not log the supplied route, which could contain private data.
            self._record("policy", None, "route_not_allowed")
            raise MonimotoApiError("route_not_allowed")
        if time.monotonic() < self._cooldown_until:
            self._record(stage, None, "cooldown")
            raise MonimotoRateLimitError("rate_limited")
        if auth_request:
            self._check_auth_guard(stage)
        self._check_expect_header(stage, kwargs.get("headers"))
        self._request_count += 1
        status = None
        try:
            request = getattr(self._session, method)
            async with request(self._api_host + path, ssl=True, allow_redirects=False,
                               timeout=aiohttp.ClientTimeout(total=30), expect100=False, **kwargs) as resp:
                status = resp.status
                self._record(stage, status, "response")
                if status == 417:
                    self._record(stage, status, "client_rejected")
                    self._auth_guard.block(max(7200, self._retry_delay(resp.headers.get("Retry-After"))),
                                           "client_rejected")
                    rejection = self._last_client_rejection
                    rejection["response_category"] = await _classify_client_rejection(resp)
                    raise MonimotoAuthError("client_rejected")
                if status == 401:
                    self._record(stage, status, "unauthorized")
                    raise MonimotoAuthError("unauthorized")
                if status == 403:
                    self._record(stage, status, "forbidden")
                    raise MonimotoAuthError("forbidden")
                if status == 429:
                    delay = self._retry_delay(resp.headers.get("Retry-After"))
                    self._cooldown_until = time.monotonic() + delay
                    self._auth_guard.block(delay, "rate_limited")
                    self._record(stage, status, "rate_limited")
                    raise MonimotoRateLimitError("rate_limited")
                if not 200 <= status < 300:
                    self._record(stage, status, "http_error")
                    # An outage is not an authentication failure.
                    if auth_request and status in (400, 422):
                        raise MonimotoAuthError(f"http_{status}")
                    raise MonimotoApiError(f"http_{status}")
                data = {} if status == 204 else await resp.json(content_type=None)
                self._record(stage, status, "ok")
                return data
        except (aiohttp.ClientError, TimeoutError, ValueError):
            self._record(stage, status, "request_failed")
            raise MonimotoApiError("request_failed") from None

    async def async_request_email_login(self):
        data = await self._request("post", ENDPOINT_AUTH_LOGIN, stage="login", auth_request=True,
            auth=self._basic_auth("login"), json={"email": self._email, "firebase_user_id": None,
                                          "language": "en", "phone": None})
        if not isinstance(data, dict) or not data.get("uid") or not data.get("email_challenge"):
            raise MonimotoAuthError("invalid_challenge")
        return LoginChallenge(data["uid"], data["email_challenge"], data.get("sms_challenge"))

    async def async_confirm_email_code(self, *, uid, email_challenge, email_code):
        data = await self._request("post", ENDPOINT_AUTH_CONFIRM, stage="confirm", auth_request=True,
            auth=self._basic_auth("confirm"), json={"uid": uid, "email_challenge": email_challenge,
              "email_code": email_code, "sms_challenge": None, "sms_code": None})
        return self._save_token(TokenData.from_confirm_response(data))

    async def async_refresh_token(self, observed=None):
        async with self._refresh_lock:
            self._persist_pending_token()
            if observed is not None and self._token is not observed:
                return self._token
            if self._refresh_outcome_unknown:
                self._record("refresh", None, "previous_refresh_outcome_unknown")
                raise MonimotoApiError("previous_refresh_outcome_unknown")
            if not self._token or not self._token.refresh_token:
                self._record("refresh", None, "no_refresh_token")
                self._refresh_result = "no_refresh_token"
                raise MonimotoAuthError("no_refresh_token")
            previous = self._token.refresh_token
            # Preflight before recording the pending grant. No write when the
            # client has no authorized credentials or is already rate limited.
            auth = self._basic_auth("refresh")
            self._check_auth_guard("refresh")
            self._check_expect_header("refresh")
            if time.monotonic() < self._cooldown_until:
                self._record("refresh", None, "cooldown")
                raise MonimotoRateLimitError("rate_limited")
            if self._on_refresh_pending:
                try:
                    self._on_refresh_pending(True)
                except Exception:
                    self._refresh_result = "storage_failed"
                    self._refresh_outcome_unknown = True
                    raise MonimotoApiError("refresh_marker_storage_failed") from None
            self._refresh_outcome_unknown = True
            try:
                data = await self._request("post", ENDPOINT_AUTH_TOKENS, stage="refresh", auth_request=True,
                    auth=auth, json={"refresh_token": previous})
                token = TokenData.from_refresh_response(data)
                if not token.refresh_token:
                    token.refresh_token = previous
            except asyncio.CancelledError:
                self._refresh_result = "cancelled_after_request"
                raise
            except MonimotoApiError as err:
                self._refresh_result = str(err)
                status = self._last_request["http_status"]
                # Explicit rejection is not a successful rotation. All other
                # outcomes (including redirects and malformed 2xx) fail closed.
                if status in (400, 401, 403, 417, 422, 429):
                    if self._on_refresh_pending:
                        try:
                            self._on_refresh_pending(False)
                        except Exception:
                            self._refresh_result = "storage_failed"
                            raise MonimotoApiError("refresh_marker_storage_failed") from None
                    self._refresh_outcome_unknown = False
                raise
            # A rotated token must be saved before any further cloud request.
            # Keep it in memory even if local persistence fails: the old token
            # may already have been invalidated by the server.
            try:
                self._save_token(token)
            except Exception:
                self._refresh_result = "storage_failed"
                raise MonimotoApiError("token_storage_failed") from None
            self._last_refresh_success_at = datetime.now(UTC).isoformat()
            self._refresh_result = "ok"
            return token

    async def _ensure_token(self):
        self._persist_pending_token()
        token = self._token
        if not token:
            self._record("authentication", None, "not_authenticated")
            raise MonimotoAuthError("not_authenticated")
        if token.expires_at <= datetime.now(UTC):
            await self.async_refresh_token(token)

    async def _get_json(self, path, *, stage, params=None):
        await self._ensure_token()
        observed = self._token
        try:
            return await self._request("get", path, stage=stage, headers=self._bearer_headers(), params=params)
        except MonimotoAuthError as err:
            if str(err) != "unauthorized":
                raise
        await self.async_refresh_token(observed)
        return await self._request("get", path, stage=stage, headers=self._bearer_headers(), params=params)

    async def _post_json(self, path, payload):
        if not self._allow_commands:
            raise MonimotoApiError("commands_disabled")
        await self._ensure_token()
        # Never replay a physical command after an ambiguous failure.
        return await self._request("post", path, stage="command", headers=self._bearer_headers(), json=payload)

    async def async_get_devices(self) -> list[MonimotoDevice]:
        data = await self._get_json(ENDPOINT_DEVICES, stage="devices")
        if not isinstance(data, list) or any(not isinstance(item, dict) for item in data):
            self._record("devices", self._last_request["http_status"], "invalid_payload")
            raise MonimotoApiError("invalid_payload")
        try:
            devices = [MonimotoDevice.from_api(item) for item in data]
            if any(not item.blename for item in devices) or len({d.device_id for d in devices}) != len(devices):
                raise ValueError
            return devices
        except (ValueError, TypeError, AttributeError, IndexError):
            self._record("devices", self._last_request["http_status"], "invalid_payload")
            raise MonimotoApiError("invalid_payload") from None

    async def async_get_reports(self, blename: str, *, from_unix: int) -> list[MonimotoReport]:
        data = await self._get_json(
            ENDPOINT_REPORTS_TMPL.format(blename=quote(blename, safe="")),
            stage="reports", params={"from": from_unix},
        )
        if not isinstance(data, list) or any(not isinstance(item, dict) for item in data):
            self._record("reports", self._last_request["http_status"], "invalid_payload")
            raise MonimotoApiError("invalid_payload")
        try:
            return [MonimotoReport.from_api(item) for item in data]
        except (ValueError, TypeError, AttributeError, IndexError):
            self._record("reports", self._last_request["http_status"], "invalid_payload")
            raise MonimotoApiError("invalid_payload") from None

    async def async_set_tracking(self, blename: str, enabled: bool) -> dict[str, Any]:
        return await self._post_json(
            ENDPOINT_TRACK_TMPL.format(blename=quote(blename, safe="")),
            {"tracking": 1 if enabled else 0},
        )

    async def async_set_snooze(self, blename: str, duration_sec: int) -> dict[str, Any]:
        return await self._post_json(
            ENDPOINT_SNOOZE_TMPL.format(blename=quote(blename, safe="")),
            {"duration_sec": duration_sec},
        )

    async def async_trigger_alarm(self, blename: str, forced_alarm: bool = True) -> dict[str, Any]:
        return await self._post_json(
            ENDPOINT_ALARM_TMPL.format(blename=quote(blename, safe="")),
            {"forced_alarm": forced_alarm},
        )

    async def async_noop(self) -> None:
        return None
