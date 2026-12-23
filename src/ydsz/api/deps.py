"""FastAPI Depends, JWT helpers, and auth routing."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any, cast

from fastapi import Depends, Header, Query, Request

from ydsz.infra.auth.agent_access import agent_request_allowed
from ydsz.infra.auth.tokens import PURPOSE_ACCESS, PURPOSE_AGENT
from ydsz.infra.auth.tokens import InvalidToken as InvalidToken
from ydsz.infra.auth.tokens import TokenExpired as TokenExpired
from ydsz.infra.auth.tokens import decode_token as decode_token
from ydsz.infra.auth.tokens import sign_token as sign_token
from ydsz.infra.auth.tokens import token_mfa_version as token_mfa_version
from ydsz.infra.auth.tokens import token_password_version as token_password_version
from ydsz.infra.auth.tokens import token_purpose as token_purpose
from ydsz.infra.errors import ErrorCode, YdszError
from ydsz.infra.users.permissions import PERMISSIONS, user_has_permission

if TYPE_CHECKING:
    from ydsz.infra.server import YdszServer
    from ydsz.infra.users.identity import User
else:
    from ydsz.infra.users.identity import User


# Sliding renew: when remaining life is below this fraction of configured TTL,
# middleware issues a fresh access token via ACCESS_TOKEN_RESPONSE_HEADER.
ACCESS_TOKEN_RESPONSE_HEADER = "X-Ydsz-Access-Token"
_SLIDING_RENEW_REMAINING_FRACTION = 1 / 3


# Paths that bypass JWT middleware (setup wizard, health, login, public market).
_JWT_EXEMPT_PREFIXES = (
    "/api/setup/",
    "/api/health/",
    "/api/i18n/",
    "/api/connectors/oauth/callback",
    "/api/internal/mcp/",
    # Short-lived download links: the unguessable token is the credential.
    "/api/downloads/link/",
    # Read-only conversation links: the unguessable token is the credential.
    "/api/shares/",
    # Marketplace: public browse/search/detail/installed (read-only surface).
    "/api/market/",
)
_JWT_EXEMPT_EXACT = (
    "/api/health",
    "/api/memory-mcp/codex-review",  # Checks live Memory credential and per-token model grant.
    "/api/memory-mcp/codex-config",  # Authenticated through the live Memory space token.
    "/api/auth/login",
    # Desktop shells renew an expired session here; the device token is the
    # credential and the router enforces shell-flag + loopback + digest match.
    "/api/auth/device/token",
    "/api/auth/captcha",
    "/api/auth/oidc/status",
    "/api/auth/oidc/start",
    "/api/auth/oidc/callback",
    "/api/auth/oidc/exchange",
    "/api/auth/oauth/status",
    "/api/auth/oauth/start",
    "/api/auth/oauth/callback",
    "/api/auth/oauth/exchange",
    "/api/auth/ldap/status",
    "/api/auth/mfa/verify",
    "/api/auth/mfa/passkey/options",
    "/api/auth/invite/validate",
    "/api/auth/invite/redeem",
    "/api/docs",
    "/api/openapi.json",
)


def is_jwt_exempt_path(path: str) -> bool:
    return path in _JWT_EXEMPT_EXACT or any(path.startswith(p) for p in _JWT_EXEMPT_PREFIXES)


def enforce_agent_token_boundary(request: Request, server: YdszServer) -> None:
    """Refuse an ``agent`` token outside its boundary, on every route.

    Runs before the JWT exemptions: sign-in and other public routes ignore the
    bearer token, so they would otherwise accept a request the agent boundary
    forbids.
    """
    from ydsz.infra.auth.tokens import signed_token_purpose

    raw = extract_raw_token(
        authorization=request.headers.get("authorization"),
        access_token=request.query_params.get("access_token"),
    )
    if not raw or server.services is None:
        return
    secret = server.services.secret_repo.get("jwt")
    if secret is None or signed_token_purpose(secret, raw) != PURPOSE_AGENT:
        return
    if not agent_request_allowed(request.method, request.url.path):
        raise YdszError(ErrorCode.FORBIDDEN, "not available to agents")


def is_jwt_exempt_request(request: Request) -> bool:
    return is_jwt_exempt_path(request.url.path)


def get_server(request: Request) -> YdszServer:
    server: YdszServer = request.app.state.ydsz_server
    if not getattr(server, "_started", False):
        raise YdszError(ErrorCode.INTERNAL_ERROR, "server not started")
    return server


def require_database(server: YdszServer) -> None:
    """Raise when the control-plane DB has not been bound yet (deferred setup)."""
    if not server.database_bound:
        raise YdszError(
            ErrorCode.SETUP_REQUIRED,
            "control-plane database not configured yet",
            status=503,
        )


PLUGIN_APP_COOKIE = "ydsz_plugin_app_session"


def extract_raw_token(
    *,
    authorization: str | None = None,
    access_token: str | None = None,
    cookie: str | None = None,
) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    if access_token:
        return access_token
    return cookie


def plugin_app_payload(server: YdszServer, request: Request) -> dict[str, Any] | None:
    """Decode the path-scoped iframe cookie for a plugin UI asset request.

    Returns ``None`` when the request carries no usable plugin-app session, so
    the caller can fall back to the normal credential check.
    """
    path = request.url.path
    prefix = "/api/plugins/"
    if not path.startswith(prefix):
        return None
    rest = path[len(prefix) :]
    plugin_id, sep, tail = rest.partition("/")
    if not sep or not tail.startswith("ui/"):
        return None
    raw = request.cookies.get(PLUGIN_APP_COOKIE)
    if not raw:
        return None
    try:
        payload = _decode(server, raw)
    except YdszError:
        return None
    from ydsz.infra.auth.tokens import PURPOSE_PLUGIN_APP, token_purpose

    if token_purpose(payload) != PURPOSE_PLUGIN_APP:
        return None
    if payload.get("plugin_id") != plugin_id:
        return None
    return payload


def _decode(server: YdszServer, token: str) -> dict[str, Any]:
    assert server.services is not None
    secret = server.services.secret_repo.get("jwt")
    if secret is None:
        raise YdszError(ErrorCode.INTERNAL_ERROR, "jwt secret missing")
    try:
        return decode_token(secret, token)
    except TokenExpired as exc:
        raise YdszError(ErrorCode.TOKEN_EXPIRED, "token expired") from exc
    except InvalidToken as exc:
        raise YdszError(ErrorCode.AUTH_FAILED, "invalid token") from exc


def resolve_user_from_token(
    server: YdszServer,
    token: str,
    *,
    method: str | None = None,
    path: str | None = None,
) -> User:
    """Resolve the user of an access token.

    ``agent`` tokens (minted by the ``octop_api`` tool) are accepted too, but
    only when the caller passes the request ``method`` and ``path`` and they
    fall inside :func:`ydsz.infra.auth.agent_access.agent_request_allowed`.
    """
    payload = _decode(server, token)
    try:
        purpose = token_purpose(payload)
    except InvalidToken as exc:
        raise YdszError(ErrorCode.AUTH_FAILED, "invalid token") from exc
    if purpose == PURPOSE_AGENT and (
        method is None or path is None or not agent_request_allowed(method, path)
    ):
        raise YdszError(ErrorCode.FORBIDDEN, "not available to agents")
    # Fail closed: only access tokens are accepted on normal API paths.
    # Missing purpose counts as access while the user's mfa_version is still 0.
    assert server.services is not None
    assert server.user_manager is not None
    user = server.user_manager.get_by_id(int(payload["sub"]))
    if user is None:
        raise YdszError(ErrorCode.USER_DISABLED, "user not active")
    row = server.services.user_repo.get(user.id)
    current_version = int(row.mfa_version) if row is not None else 0
    if purpose is None:
        if current_version != 0:
            raise YdszError(ErrorCode.AUTH_FAILED, "invalid token")
    elif purpose not in (PURPOSE_ACCESS, PURPOSE_AGENT):
        raise YdszError(ErrorCode.AUTH_FAILED, "invalid token")
    try:
        claim_version = token_mfa_version(payload)
        claim_password_version = token_password_version(payload)
    except InvalidToken as exc:
        raise YdszError(ErrorCode.AUTH_FAILED, "invalid token") from exc
    if claim_version != current_version:
        raise YdszError(ErrorCode.AUTH_FAILED, "invalid token")
    current_password_version = int(row.password_version) if row is not None else 0
    if claim_password_version != current_password_version:
        raise YdszError(ErrorCode.AUTH_FAILED, "invalid token")
    return user


def maybe_sliding_renew_token(server: YdszServer, token: str, user: User) -> str | None:
    """Return a fresh access token when ``token`` is past the sliding renew threshold.

    Threshold is one-third of ``access_token_ttl_seconds`` remaining. Active clients
    that pick up ``ACCESS_TOKEN_RESPONSE_HEADER`` stay signed in without re-login.
    The renewed token carries an updated ``lat`` (last-activity) field, which the
    idle-timeout middleware uses to decide whether the session has gone stale.
    """
    assert server.services is not None
    payload = _decode(server, token)
    ttl = int(server.services.config.access_token_ttl_seconds)
    remaining = int(payload["exp"]) - int(time.time())
    threshold = max(1, int(ttl * _SLIDING_RENEW_REMAINING_FRACTION))
    if remaining >= threshold:
        return None
    secret = server.services.secret_repo.get("jwt")
    if secret is None:
        raise YdszError(ErrorCode.INTERNAL_ERROR, "jwt secret missing")
    row = server.services.user_repo.get(user.id)
    mfa_version = int(row.mfa_version) if row is not None else 0
    password_version = int(row.password_version) if row is not None else 0
    return sign_token(
        secret,
        sub=user.id,
        uname=user.username,
        role=user.role,
        purpose=PURPOSE_ACCESS,
        ttl_seconds=ttl,
        mfa_version=mfa_version,
        password_version=password_version,
        lat=int(time.time()),
    )


def authenticate_request(request: Request, server: YdszServer) -> User:
    raw = extract_raw_token(
        authorization=request.headers.get("authorization"),
        access_token=request.query_params.get("access_token"),
    )
    if not raw:
        raise YdszError(ErrorCode.AUTH_FAILED, "missing credentials")
    return resolve_user_from_token(server, raw, method=request.method, path=request.url.path)


async def current_user(
    request: Request,
    server: YdszServer = Depends(get_server),
    authorization: str | None = Header(None),
    access_token: str | None = Query(None),
) -> User:
    cached = getattr(request.state, "ydsz_user", None)
    if cached is not None:
        return cast("User", cached)
    raw = extract_raw_token(authorization=authorization, access_token=access_token)
    if not raw:
        raise YdszError(ErrorCode.AUTH_FAILED, "missing credentials")
    return resolve_user_from_token(server, raw, method=request.method, path=request.url.path)


async def optional_user(
    request: Request,
    server: YdszServer = Depends(get_server),
    authorization: str | None = Header(None),
    access_token: str | None = Query(None),
) -> User | None:
    """Like ``current_user`` but returns None instead of raising when the
    request carries no / invalid credentials. Used by public-read endpoints
    such as the marketplace list/search/detail routes."""
    cached = getattr(request.state, "ydsz_user", None)
    if cached is not None:
        return cast("User", cached)
    raw = extract_raw_token(authorization=authorization, access_token=access_token)
    if not raw:
        return None
    try:
        return resolve_user_from_token(server, raw, method=request.method, path=request.url.path)
    except Exception:
        return None


def require_permission(key: str) -> Callable[..., Awaitable[User]]:
    """Dependency factory: require the module permission ``key``.

    ``admin`` is bypassed inside ``user_has_permission``. Unknown keys fail
    fast at construction so typos cannot silently grant access.
    """
    if key not in PERMISSIONS:
        raise RuntimeError(f"unknown permission key: {key}")

    async def _dep(user: User = Depends(current_user)) -> User:
        if not user_has_permission(user, key):
            raise YdszError(
                ErrorCode.FORBIDDEN,
                "permission required",
                details={"permission": key},
            )
        return user

    return _dep


def require_admin() -> Callable[..., Awaitable[User]]:
    """Dependency factory: require the admin role (no module key)."""

    async def _dep(user: User = Depends(current_user)) -> User:
        if not user.is_admin:
            raise YdszError(ErrorCode.FORBIDDEN, "admin required")
        return user

    return _dep
