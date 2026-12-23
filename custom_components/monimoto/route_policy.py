"""Restrict requests to the existing, reviewed route set.

APK discoveries are documentation only, not a permit to invoke them.
"""
import re
from urllib.parse import unquote

_FIXED = {
    ("post", "login"): "/auth/login",
    ("post", "confirm"): "/auth/confirm",
    ("post", "refresh"): "/auth/tokens",
    ("get", "devices"): "/devices",
}
_DEVICE = re.compile(r"/device/((?:[A-Za-z0-9._~-]|%[0-9A-Fa-f]{2})+)/(reports|track|snooze|alarm)\Z")


def is_allowed_request(method: str, path: str, stage: str, *, allow_commands: bool) -> bool:
    fixed = _FIXED.get((method, stage))
    if fixed is not None:
        return path == fixed
    match = _DEVICE.fullmatch(path)
    if not match:
        return False
    device = unquote(match[1])
    if device in (".", "..") or any(c in device for c in "/\\%") or any(ord(c) < 32 or ord(c) == 127 for c in device):
        return False
    if method == "get" and stage == "reports":
        return match[2] == "reports"
    return (
        allow_commands and method == "post" and stage == "command"
        and match[2] in {"track", "snooze", "alarm"}
    )
