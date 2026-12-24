# !/usr/bin/env python3
# -*- coding:utf-8 -*-
"""Authentication helper for the agentUniverse HTTP service endpoints.

The agent service API executes configured agents on behalf of the caller. It
must never be reachable anonymously unless an operator explicitly opts out.
API keys are read from ``[HTTP_SERVER] service_api_keys`` in ``config.toml``
(or the ``AGENTUNIVERSE_SERVICE_API_KEYS`` environment variable, comma
separated). Callers send ``Authorization: Bearer <key>`` or ``X-API-Key``.
"""
import hmac
import os
import threading
from functools import wraps

from flask import jsonify, make_response, request

_ENV_KEYS = "AGENTUNIVERSE_SERVICE_API_KEYS"
_ENV_SINGLE_KEY = "AGENTUNIVERSE_API_KEY"

_lock = threading.Lock()
_api_keys: tuple[str, ...] = ()
_allow_unauthenticated: bool = False


def _normalise_keys(value) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        candidates = value.split(",")
    elif isinstance(value, (list, tuple, set)):
        candidates = list(value)
    else:
        return ()
    return tuple(k.strip() for k in candidates if isinstance(k, str) and k.strip())


def configure_service_auth(http_server_config: dict | None = None) -> None:
    """Configure service endpoint authentication from config/env.

    Secure by default: when no API key is configured, all service endpoints
    reject requests until the operator either configures a key or explicitly
    sets ``allow_unauthenticated_service_run = true`` (or
    ``AGENTUNIVERSE_ALLOW_UNAUTHENTICATED_SERVICE_RUN=1``).
    """
    global _api_keys, _allow_unauthenticated
    config = http_server_config or {}
    keys = _normalise_keys(config.get("service_api_keys"))
    if not keys:
        keys = _normalise_keys(config.get("api_key"))
    if not keys:
        keys = _normalise_keys(os.environ.get(_ENV_KEYS))
    if not keys:
        keys = _normalise_keys(os.environ.get(_ENV_SINGLE_KEY))
    allow = config.get("allow_unauthenticated_service_run", False)
    if isinstance(allow, str):
        allow = allow.strip().lower() in ("1", "true", "yes", "on")
    if os.environ.get("AGENTUNIVERSE_ALLOW_UNAUTHENTICATED_SERVICE_RUN", "").strip().lower() in (
        "1", "true", "yes", "on"
    ):
        allow = True
    with _lock:
        _api_keys = keys
        _allow_unauthenticated = bool(allow)


def reset_service_auth() -> None:
    """Reset configured authentication state (used by tests)."""
    global _api_keys, _allow_unauthenticated
    with _lock:
        _api_keys = ()
        _allow_unauthenticated = False


def _configured_keys() -> tuple[str, ...]:
    with _lock:
        return _api_keys


def _unauthenticated_allowed() -> bool:
    with _lock:
        return _allow_unauthenticated


def extract_api_key(headers) -> str:
    authorization = headers.get("Authorization", "") or ""
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return (headers.get("X-API-Key", "") or "").strip()


def is_valid_api_key(candidate: str) -> bool:
    if not candidate:
        return False
    return any(hmac.compare_digest(candidate, key) for key in _configured_keys())


def _json_error(message: str, status_code: int):
    payload = {
        "success": False,
        "result": None,
        "message": message,
        "request_id": None,
    }
    return make_response(jsonify(payload), status_code)


def require_service_auth(func):
    """Reject anonymous/invalid requests to sensitive HTTP endpoints."""

    @wraps(func)
    def wrapper(*args, **kwargs):
        if _unauthenticated_allowed():
            return func(*args, **kwargs)
        keys = _configured_keys()
        if not keys:
            return _json_error(
                "Service authentication is not configured. Configure "
                "[HTTP_SERVER] service_api_keys (or AGENTUNIVERSE_SERVICE_API_KEYS) "
                "and send it as Authorization: Bearer <key> or X-API-Key. "
                "Anonymous /service_run access is disabled by default.",
                401,
            )
        if not is_valid_api_key(extract_api_key(request.headers)):
            return _json_error("Missing or invalid service API key.", 401)
        return func(*args, **kwargs)

    return wrapper
