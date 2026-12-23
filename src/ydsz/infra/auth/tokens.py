"""Access-token JWT helpers shared by HTTP auth and infra (Bridge)."""

from __future__ import annotations

import secrets
import time
from typing import Any

import jwt

PURPOSE_ACCESS = "access"
PURPOSE_MFA = "mfa"
PURPOSE_REAUTH = "reauth"
PURPOSE_AGENT = "agent"
PURPOSE_PLUGIN_APP = "plugin_app"
_VALID_PURPOSES = frozenset(
    {PURPOSE_ACCESS, PURPOSE_MFA, PURPOSE_REAUTH, PURPOSE_AGENT, PURPOSE_PLUGIN_APP}
)
MFA_TOKEN_TTL_SECONDS = 300
REAUTH_TOKEN_TTL_SECONDS = 300
AGENT_TOKEN_TTL_SECONDS = 120
PLUGIN_APP_TOKEN_TTL_SECONDS = 1800


class InvalidToken(Exception): ...


class TokenExpired(InvalidToken): ...


def sign_token(
    secret: bytes,
    *,
    sub: int,
    uname: str,
    role: str,
    ttl_seconds: int = 86400,
    lat: int | None = None,
    purpose: str | None = None,
    plugin_id: str | None = None,
    app_id: str | None = None,
    mfa_version: int = 0,
    password_version: int = 0,
    amr: str | None = None,
    jti: str | None = None,
    agent_id: str | None = None,
) -> str:
    now = int(time.time())
    if purpose is not None and purpose not in _VALID_PURPOSES:
        raise ValueError(f"invalid token purpose: {purpose!r}")
    payload: dict[str, Any] = {
        "sub": str(sub),
        "uname": uname,
        "role": role,
        "iat": now,
        "exp": now + ttl_seconds,
    }
    if purpose is not None:
        payload["purpose"] = purpose
    if purpose == PURPOSE_PLUGIN_APP:
        if not plugin_id or not app_id:
            raise ValueError("plugin_app tokens require plugin_id and app_id")
        payload["plugin_id"] = plugin_id
        payload["app_id"] = app_id
        payload["jti"] = jti or secrets.token_urlsafe(16)
    elif purpose == PURPOSE_MFA:
        payload["amr"] = amr or ""
        payload["jti"] = jti or secrets.token_urlsafe(16)
    elif purpose == PURPOSE_REAUTH:
        payload["jti"] = jti or secrets.token_urlsafe(16)
    elif purpose == PURPOSE_AGENT:
        if not agent_id:
            raise ValueError("agent tokens require agent_id")
        payload["agent_id"] = agent_id
        payload["jti"] = jti or secrets.token_urlsafe(16)
    if mfa_version:
        payload["mfa_version"] = int(mfa_version)
    if password_version:
        payload["password_version"] = int(password_version)
    if lat is None:
        payload["lat"] = now
    else:
        payload["lat"] = lat
    return jwt.encode(payload, secret, algorithm="HS256")


def token_purpose(payload: dict[str, Any]) -> str | None:
    """Return the purpose claim, or ``None`` when absent (legacy tokens)."""
    raw = payload.get("purpose")
    if raw is None:
        return None
    if raw not in _VALID_PURPOSES:
        raise InvalidToken(f"invalid purpose: {raw!r}")
    return str(raw)


def token_mfa_version(payload: dict[str, Any]) -> int:
    """Absent ``mfa_version`` claim is 0 (pre-MFA tokens)."""
    return _optional_int_claim(payload, "mfa_version")


def token_password_version(payload: dict[str, Any]) -> int:
    """Absent ``password_version`` claim is 0 (tokens issued before the claim)."""
    return _optional_int_claim(payload, "password_version")


def _optional_int_claim(payload: dict[str, Any], key: str) -> int:
    raw = payload.get(key)
    if raw is None:
        return 0
    try:
        return int(raw)
    except (TypeError, ValueError) as exc:
        raise InvalidToken(f"invalid {key}") from exc


def signed_token_purpose(secret: bytes, token: str) -> str | None:
    """Purpose of a token whose signature is valid, even if it has expired."""
    try:
        payload = jwt.decode(token, secret, algorithms=["HS256"], options={"verify_exp": False})
    except jwt.InvalidTokenError:
        return None
    return token_purpose(payload)


def decode_token(secret: bytes, token: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(token, secret, algorithms=["HS256"])
        if "sub" in payload:
            payload["sub"] = int(payload["sub"])
        return payload
    except jwt.ExpiredSignatureError as exc:
        raise TokenExpired() from exc
    except jwt.InvalidTokenError as exc:
        raise InvalidToken(str(exc)) from exc


def token_last_activity(payload: dict[str, Any]) -> int:
    """Return the last-activity timestamp from a decoded token payload.

    Falls back to ``iat`` (issued-at) when the ``lat`` field is absent,
    which keeps pre-change tokens working with the idle-timeout feature.
    """
    return int(payload.get("lat") or payload.get("iat") or 0)
