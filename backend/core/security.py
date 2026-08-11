"""Small dependency-light authentication primitives."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError

from core.config import settings

_password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, encoded: str) -> bool:
    try:
        return _password_hasher.verify(encoded, password)
    except (VerifyMismatchError, VerificationError):
        return False


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _sign(header: str, payload: str) -> str:
    message = f"{header}.{payload}".encode()
    return _b64(hmac.new(settings.auth_secret.encode(), message, hashlib.sha256).digest())


def create_access_token(*, user_id: int, workspace_id: int, role: str) -> tuple[str, int]:
    expires_in = settings.access_token_minutes * 60
    header = _b64(b'{"alg":"HS256","typ":"JWT"}')
    payload = _b64(json.dumps({
        "sub": str(user_id),
        "workspace_id": workspace_id,
        "role": role,
        "type": "access",
        "exp": int(time.time()) + expires_in,
    }, separators=(",", ":")).encode())
    return f"{header}.{payload}.{_sign(header, payload)}", expires_in


def decode_access_token(token: str) -> dict[str, Any] | None:
    parts = token.split(".")
    if len(parts) != 3:
        return None
    header, payload, signature = parts
    if not hmac.compare_digest(signature, _sign(header, payload)):
        return None
    try:
        data = json.loads(_unb64(payload))
    except (ValueError, json.JSONDecodeError):
        return None
    if data.get("type") != "access" or int(data.get("exp", 0)) <= int(time.time()):
        return None
    return data


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def refresh_token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
