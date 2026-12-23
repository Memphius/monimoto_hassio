from __future__ import annotations

import asyncio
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


class MonimotoApiError(Exception):
    """Sanitized API failure."""


class MonimotoAuthError(MonimotoApiError):
    """Authentication failure."""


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
                 client_id=None, client_secret=None, on_token=None, allow_commands=False):
        if api_host.rstrip("/") != DEFAULT_API_HOST or verify_ssl is not True:
            raise MonimotoAuthError("unsafe_configuration")
        self._session = session
        self._email = email.strip().lower()
        self._api_host = DEFAULT_API_HOST
        self._client_id = client_id
        self._client_secret = client_secret
        self._on_token = on_token
        self._allow_commands = allow_commands
        self._token = None
        self._refresh_lock = asyncio.Lock()

    @property
    def token(self):
        return self._token

    def set_token(self, token):
        self._token = token

    def _save_token(self, token):
        self._token = token
        if self._on_token:
            self._on_token(token)
        return token

    def _basic_auth(self):
        if not self._client_id or not self._client_secret:
            raise MonimotoAuthError("client_credentials_required")
        return aiohttp.BasicAuth(self._client_id, self._client_secret)

    def _bearer_headers(self):
        if not self._token:
            raise MonimotoAuthError("not_authenticated")
        return {"Authorization": f"Bearer {self._token.access_token}",
                "Accept": "application/json", "Accept-Language": "en"}

    async def _request(self, method, path, *, auth_request=False, **kwargs):
        try:
            request = getattr(self._session, method)
            async with request(self._api_host + path, ssl=True, allow_redirects=False,
                               timeout=aiohttp.ClientTimeout(total=30), **kwargs) as resp:
                status = resp.status
                if status == 417:
                    raise MonimotoAuthError("client_rejected")
                if status == 401:
                    raise MonimotoAuthError("unauthorized")
                if status == 403:
                    raise MonimotoAuthError("forbidden")
                if status == 429:
                    raise MonimotoApiError("rate_limited")
                if not 200 <= status < 300:
                    if auth_request:
                        raise MonimotoAuthError(f"http_{status}")
                    raise MonimotoApiError(f"http_{status}")
                if status == 204:
                    return {}
                return await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError):
            raise MonimotoApiError("request_failed") from None

    async def async_request_email_login(self):
        data = await self._request("post", ENDPOINT_AUTH_LOGIN, auth_request=True,
            auth=self._basic_auth(), json={"email": self._email, "firebase_user_id": None,
                                          "language": "en", "phone": None})
        if not isinstance(data, dict) or not data.get("uid") or not data.get("email_challenge"):
            raise MonimotoAuthError("invalid_challenge")
        return LoginChallenge(data["uid"], data["email_challenge"], data.get("sms_challenge"))

    async def async_confirm_email_code(self, *, uid, email_challenge, email_code):
        data = await self._request("post", ENDPOINT_AUTH_CONFIRM, auth_request=True,
            auth=self._basic_auth(), json={"uid": uid, "email_challenge": email_challenge,
              "email_code": email_code, "sms_challenge": None, "sms_code": None})
        return self._save_token(TokenData.from_confirm_response(data))

    async def async_refresh_token(self, observed=None):
        async with self._refresh_lock:
            if observed is not None and self._token is not observed:
                return self._token
            if not self._token or not self._token.refresh_token:
                raise MonimotoAuthError("no_refresh_token")
            previous = self._token.refresh_token
            data = await self._request("post", ENDPOINT_AUTH_TOKENS, auth_request=True,
                auth=self._basic_auth(), json={"refresh_token": previous})
            token = TokenData.from_refresh_response(data)
            if not token.refresh_token:
                token.refresh_token = previous
            return self._save_token(token)

    async def _ensure_token(self):
        token = self._token
        if not token:
            raise MonimotoAuthError("not_authenticated")
        if token.expires_at <= datetime.now(UTC):
            await self.async_refresh_token(token)

    async def _get_json(self, path, *, params=None):
        await self._ensure_token()
        observed = self._token
        try:
            return await self._request("get", path, headers=self._bearer_headers(), params=params)
        except MonimotoAuthError as err:
            if str(err) != "unauthorized":
                raise
        await self.async_refresh_token(observed)
        return await self._request("get", path, headers=self._bearer_headers(), params=params)

    async def _post_json(self, path, payload):
        if not self._allow_commands:
            raise MonimotoApiError("commands_disabled")
        await self._ensure_token()
        # Never replay a physical command after an ambiguous failure.
        return await self._request("post", path, headers=self._bearer_headers(), json=payload)

    async def async_get_devices(self) -> list[MonimotoDevice]:
        data = await self._get_json(ENDPOINT_DEVICES)
        return [MonimotoDevice.from_api(item) for item in data]

    async def async_get_reports(self, blename: str, *, from_unix: int) -> list[MonimotoReport]:
        data = await self._get_json(
            ENDPOINT_REPORTS_TMPL.format(blename=quote(blename, safe="")),
            params={"from": from_unix},
        )
        return [MonimotoReport.from_api(item) for item in data]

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
