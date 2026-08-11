from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

from core.config import settings
from core.exceptions import AppError


def validate_provider_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise AppError("Provider URL must be an http(s) URL", status_code=400, error_code="invalid_provider_url")
    if settings.app_env == "web_private":
        try:
            address = ipaddress.ip_address(parsed.hostname)
            if address.is_private or address.is_loopback or address.is_link_local or address.is_reserved:
                raise AppError("Private network Provider URLs are disabled in web_private mode", status_code=400, error_code="private_provider_url")
        except ValueError:
            hostname = parsed.hostname.lower().rstrip(".")
            if hostname in {"localhost", "metadata.google.internal"} or hostname.endswith(".local"):
                raise AppError("Local Provider URLs are disabled in web_private mode", status_code=400, error_code="private_provider_url")
    return value.rstrip("/")
