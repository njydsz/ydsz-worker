"""Per-user named policies: workspace root, token quota, and future rows."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from ydsz.infra.errors import ErrorCode, YdszError
from ydsz.infra.utils.host_dirs import (
    assert_backend_root_dirs_allowed,
    assert_safe_host_path,
    host_path_text,
    iter_local_backend_root_dirs,
    running_in_container,
)

POLICY_WORKSPACE_ROOT_DIR = "workspace_root_dir"
POLICY_TOKEN_QUOTA = "token_quota"
POLICY_MAX_AGENTS = "max_agents"


def active_policy_value(row: Any) -> str | None:
    """Return ``value`` when the policy row exists and is enabled."""
    if row is None:
        return None
    if isinstance(row, str):
        return row.strip() or None
    enabled = True
    value: Any = row
    if isinstance(row, Mapping):
        if "value" in row or "enabled" in row:
            enabled = bool(row.get("enabled", True))
            value = row.get("value")
        else:
            return None
    else:
        enabled = bool(getattr(row, "enabled", True))
        value = getattr(row, "value", None)
    if not enabled:
        return None
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()


def workspace_root_dir_of(raw: Any) -> str | None:
    if isinstance(raw, Mapping) and "value" not in raw:
        raw = raw.get(POLICY_WORKSPACE_ROOT_DIR)
        if isinstance(raw, str):
            return raw.strip() or None
        if raw is None:
            return None
    return active_policy_value(raw)


def effective_workspace_root_dir(raw: Any) -> str | None:
    """Stored workspace-root policy, ignored when Ydsz Worker runs in a container."""
    if running_in_container():
        return None
    return workspace_root_dir_of(raw)


def token_quota_of(raw: Any) -> int | None:
    if isinstance(raw, int):
        return raw
    if isinstance(raw, Mapping) and "value" not in raw:
        raw = raw.get(POLICY_TOKEN_QUOTA)
    text = active_policy_value(raw)
    if text is None:
        return None
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


def max_agents_of(raw: Any) -> int | None:
    if isinstance(raw, int):
        return raw
    if isinstance(raw, Mapping) and "value" not in raw:
        raw = raw.get(POLICY_MAX_AGENTS)
    text = active_policy_value(raw)
    if text is None:
        return None
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


def public_policy_fields(rows: Sequence[Any] | Mapping[str, str] | None) -> dict[str, Any]:
    """HTTP-facing subset of known policies (disabled / missing = unlimited)."""
    by_name: dict[str, str] = {}
    if isinstance(rows, Mapping):
        by_name = {str(key): str(value) for key, value in rows.items() if value}
    elif rows:
        for row in rows:
            name = getattr(row, "name", None)
            value = active_policy_value(row)
            if isinstance(name, str) and value is not None:
                by_name[name] = value
    return {
        "workspace_root_dir": workspace_root_dir_of(by_name),
        "token_quota": token_quota_of(by_name.get(POLICY_TOKEN_QUOTA)),
        "max_agents": max_agents_of(by_name.get(POLICY_MAX_AGENTS)),
    }


def normalize_workspace_root_dir(raw: str | None) -> str | None:
    """Return a canonical host path, or ``None`` when unrestricted.

    Setting a non-empty root is refused in container deployments — the
    container filesystem is already the isolation boundary.
    """
    if raw is None or not str(raw).strip():
        return None
    if running_in_container():
        raise YdszError(
            ErrorCode.WORKSPACE_ROOT_CONTAINER_UNSUPPORTED,
            "workspace root policy is unavailable in container deployments",
        )
    path = assert_safe_host_path(str(raw).strip(), restrict_to_home=False)
    resolved = os.path.realpath(os.fspath(path))
    drive, _tail = os.path.splitdrive(resolved)
    # Own drive root on Windows, ``/`` on POSIX. ``startswith`` after
    # ``realpath`` is the containment barrier CodeQL requires before isdir.
    base = f"{drive}{os.sep}" if drive else os.sep
    if resolved.startswith(base):
        if not os.path.isdir(resolved):
            raise YdszError(
                ErrorCode.WORKSPACE_ROOT_RESTRICTED,
                "workspace root must be a directory",
            )
        return host_path_text(path)
    raise YdszError(
        ErrorCode.WORKSPACE_ROOT_RESTRICTED,
        "path not allowed",
    )


def normalize_token_quota(raw: int | None) -> int | None:
    if raw is None:
        return None
    quota = int(raw)
    if quota < 0:
        raise YdszError(ErrorCode.FORBIDDEN, "token quota must be >= 0", status=400)
    return quota


def normalize_max_agents(raw: int | None) -> int | None:
    if raw is None:
        return None
    limit = int(raw)
    if limit < 0:
        raise YdszError(ErrorCode.FORBIDDEN, "max agents must be >= 0", status=400)
    return limit


def assert_backend_within_user_root(backend: Any, allowed_root: str | None) -> None:
    """Raise ``ValueError`` when a local backend root is outside *allowed_root*."""
    if backend is None:
        return
    if not allowed_root:
        assert_backend_root_dirs_allowed(backend, restrict_to_home=False)
        return
    for root_dir in iter_local_backend_root_dirs(backend):
        assert_safe_host_path(root_dir, restrict_to_root=allowed_root)


def raise_if_backend_outside_user_root(policy_repo: Any, user_id: int, backend: Any) -> None:
    allowed = effective_workspace_root_dir(policy_repo.get(user_id, POLICY_WORKSPACE_ROOT_DIR))
    try:
        assert_backend_within_user_root(backend, allowed)
    except ValueError as exc:
        code = (
            ErrorCode.WORKSPACE_ROOT_RESTRICTED if allowed else ErrorCode.WORKSPACE_OP_UNSUPPORTED
        )
        raise YdszError(code, str(exc)) from exc


def assert_token_quota_available(policy_repo: Any, usage_repo: Any, user_id: int) -> None:
    """Raise when the user's lifetime ``total_tokens`` is at or above quota."""
    quota = token_quota_of(policy_repo.get(user_id, POLICY_TOKEN_QUOTA))
    if quota is None:
        return
    used = int(usage_repo.total_tokens_for_user(user_id))
    if used >= quota:
        raise YdszError(
            ErrorCode.TOKEN_QUOTA_EXCEEDED,
            "token quota exceeded",
            details={"used": used, "quota": quota},
        )


def assert_agent_quota_available(policy_repo: Any, agent_repo: Any, user_id: int) -> None:
    """Raise when the user already owns ``max_agents`` expert agents."""
    limit = max_agents_of(policy_repo.get(user_id, POLICY_MAX_AGENTS))
    if limit is None:
        return
    owned = int(agent_repo.count_by_user(user_id, kind="expert"))
    if owned >= limit:
        raise YdszError(
            ErrorCode.AGENT_QUOTA_EXCEEDED,
            "agent quota exceeded",
            details={"used": owned, "quota": limit},
        )


_LOCAL_BACKEND_KINDS = {"local_shell", "filesystem"}

POLICY_WORKSPACE_ROOT_DIR = "workspace_root_dir"
POLICY_TOKEN_QUOTA = "token_quota"
POLICY_MAX_AGENTS = "max_agents"
POLICY_ALLOWED_BACKEND_TYPES = "allowed_backend_types"
POLICY_DEFAULT_BACKEND_TYPE = "default_backend_type"

# Create-time backend when the user has no default, and when an omitted spec
# is checked against the allow-list.
FALLBACK_BACKEND_TYPE = "local_shell"

# Expert-picker types. Storage kind ``shell`` is the same capability as builtin
# ``local_shell``. Builtin filesystem and storage kind ``filesystem`` share one
# type. ``composite`` is a wrapper, not a policy value.
BACKEND_POLICY_TYPES: tuple[str, ...] = (
    "local_shell",
    "filesystem",
    "cos",
    "s3",
    "oss",
    "obs",
    "tos",
    "custom",
    "postgres",
    "docker",
    "opensandbox",
    "cubesandbox",
    "e2b_compat",
)
_BACKEND_POLICY_TYPE_SET = frozenset(BACKEND_POLICY_TYPES)
_POLICY_TYPE_ALIASES = {"shell": "local_shell"}


def _backend_type_tokens(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError as exc:
                raise YdszError(
                    ErrorCode.FORBIDDEN,
                    "invalid backend type list",
                    status=400,
                ) from exc
            raw = parsed
        else:
            raw = [part.strip() for part in text.split(",")]
    if isinstance(raw, (list, tuple, set)):
        tokens: list[str] = []
        seen: set[str] = set()
        for item in raw:
            token = str(item).strip().lower()
            if not token or token in seen:
                continue
            seen.add(token)
            tokens.append(token)
        return tokens
    raise YdszError(ErrorCode.FORBIDDEN, "invalid backend type list", status=400)


def _canonical_policy_type(token: str) -> str:
    return _POLICY_TYPE_ALIASES.get(token, token)


def normalize_allowed_backend_types(raw: Any) -> str | None:
    """Return catalog-ordered types, or ``None`` when the user is unrestricted.

    Empty input clears the policy. Unknown names are rejected. ``shell`` is
    stored as ``local_shell``.
    """
    tokens = _backend_type_tokens(raw)
    if not tokens:
        return None
    selected = {_canonical_policy_type(token) for token in tokens}
    unknown = [
        token for token in tokens if _canonical_policy_type(token) not in _BACKEND_POLICY_TYPE_SET
    ]
    if unknown:
        raise YdszError(
            ErrorCode.FORBIDDEN,
            f"unknown backend types: {unknown}",
            status=400,
        )
    return ",".join(token for token in BACKEND_POLICY_TYPES if token in selected)


def normalize_default_backend_type(raw: Any) -> str | None:
    """Return one catalog type, or ``None`` when the default is unset.

    Empty input clears the policy. ``shell`` is stored as ``local_shell``.
    """
    if raw is None:
        return None
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None
        token = _canonical_policy_type(text.lower())
        if token not in _BACKEND_POLICY_TYPE_SET:
            raise YdszError(
                ErrorCode.FORBIDDEN,
                f"unknown backend type: {text}",
                status=400,
            )
        return token
    raise YdszError(ErrorCode.FORBIDDEN, "invalid default backend type", status=400)


def default_backend_type_of(raw: Any) -> str | None:
    """Stored default backend type, or ``None`` when this policy does not apply."""
    if isinstance(raw, str):
        token = raw.strip()
        if not token:
            return None
        try:
            return normalize_default_backend_type(token)
        except YdszError:
            return None
    if isinstance(raw, Mapping) and "value" not in raw and POLICY_DEFAULT_BACKEND_TYPE in raw:
        raw = raw.get(POLICY_DEFAULT_BACKEND_TYPE)
    text = active_policy_value(raw)
    if text is None:
        return None
    try:
        return normalize_default_backend_type(text)
    except YdszError:
        return None


def effective_default_backend_type(
    stored: str | None,
    allowed: list[str] | None,
) -> str:
    """Backend type used when a create call does not choose one.

    A stored default wins when it is still inside the allow-list. Otherwise
    the request means ``local_shell``. Callers reject that fallback when the
    allow-list does not include it, instead of substituting another type.
    """
    if stored and (not allowed or stored in allowed):
        return stored
    return FALLBACK_BACKEND_TYPE


def assert_default_backend_allowed(default: str | None, allowed_csv: str | None) -> None:
    """Reject a default that sits outside an enabled allow-list."""
    if not default or not allowed_csv:
        return
    allowed = {part for part in allowed_csv.split(",") if part}
    if default in allowed:
        return
    raise YdszError(
        ErrorCode.FORBIDDEN,
        "default backend type is not in the allow-list",
        status=400,
        details={"type": default},
    )


def apply_default_backend_type(policy_repo: Any, user_id: int, config: dict[str, Any]) -> None:
    """Fill a missing ``backend`` from the user's default type.

    An explicit backend is left alone. Callers that pin a managed backend
    should do that before this runs.
    """
    backend = config.get("backend")
    if isinstance(backend, str) and backend.strip():
        return
    if isinstance(backend, dict) and str(backend.get("type") or "").strip():
        return
    stored = default_backend_type_of(policy_repo.get(user_id, POLICY_DEFAULT_BACKEND_TYPE))
    allowed = allowed_backend_types_of(policy_repo.get(user_id, POLICY_ALLOWED_BACKEND_TYPES))
    kind = effective_default_backend_type(stored, allowed)
    if kind in _LOCAL_BACKEND_KINDS:
        config["backend"] = {"type": kind, "root_dir": "/", "virtual_mode": True}
        return
    config["backend"] = {"type": kind}


def allowed_backend_types_of(raw: Any) -> list[str] | None:
    """Enabled allow-list, or ``None`` when this policy does not apply."""
    if isinstance(raw, (list, tuple, set)):
        stored = normalize_allowed_backend_types(raw)
        return stored.split(",") if stored else None
    if isinstance(raw, Mapping) and "value" not in raw and POLICY_ALLOWED_BACKEND_TYPES in raw:
        raw = raw.get(POLICY_ALLOWED_BACKEND_TYPES)
    text = active_policy_value(raw)
    if text is None:
        return None
    selected = [
        _canonical_policy_type(token)
        for token in (part.strip().lower() for part in text.split(","))
        if _canonical_policy_type(token) in _BACKEND_POLICY_TYPE_SET
    ]
    ordered = [token for token in BACKEND_POLICY_TYPES if token in selected]
    return ordered or None


def backend_policy_types_in(
    spec: Any,
    *,
    named_kind: Callable[[str], str | None],
) -> set[str]:
    """Policy types referenced by an agent backend spec, including composites."""
    found: set[str] = set()

    def add_named(name: str) -> None:
        kind = named_kind(name)
        if kind:
            found.add(_canonical_policy_type(kind.strip().lower()))

    def walk(node: Any) -> None:
        if node is None:
            return
        if isinstance(node, str):
            text = node.strip()
            if not text:
                return
            if text.startswith("named:"):
                add_named(text.split(":", 1)[1])
                return
            found.add(_canonical_policy_type(text.lower()))
            return
        if not isinstance(node, dict):
            return
        kind = node.get("type")
        if not isinstance(kind, str) or not kind.strip():
            return
        kind = kind.strip().lower()
        if kind == "named":
            name = node.get("name")
            if isinstance(name, str) and name.strip():
                add_named(name.strip())
            return
        if kind == "composite":
            walk(node.get("default"))
            routes = node.get("routes")
            if isinstance(routes, dict):
                for sub in routes.values():
                    walk(sub)
            return
        found.add(_canonical_policy_type(kind))

    walk(spec)
    return found


def _is_missing_backend_spec(spec: Any) -> bool:
    if spec is None or spec == {}:
        return True
    return isinstance(spec, str) and not spec.strip()


def raise_if_backend_types_disallowed(
    policy_repo: Any,
    user_id: int,
    backend: Any,
    *,
    named_kind: Callable[[str], str | None],
    previous: Any = None,
) -> None:
    """Reject backend types outside the user's allow-list.

    A missing policy is unrestricted. On update, types already stored on the
    agent stay valid so an unrelated edit can still save. Omitted or empty
    backend specs resolve to ``local_shell`` at runtime and are always checked
    as ``local_shell``.
    """
    allowed = allowed_backend_types_of(policy_repo.get(user_id, POLICY_ALLOWED_BACKEND_TYPES))
    if not allowed:
        return
    allowed_set = set(allowed)
    if _is_missing_backend_spec(backend):
        used = {"local_shell"}
    else:
        used = backend_policy_types_in(backend, named_kind=named_kind)
    if previous is not None:
        used -= backend_policy_types_in(previous, named_kind=named_kind)
    blocked = [
        token for token in BACKEND_POLICY_TYPES if token in used and token not in allowed_set
    ]
    blocked.extend(sorted(used - allowed_set - _BACKEND_POLICY_TYPE_SET))
    if not blocked:
        return
    types = ", ".join(blocked)
    raise YdszError(
        ErrorCode.BACKEND_TYPE_NOT_ALLOWED,
        f"backend types not allowed: {types}",
        details={"types": types},
    )
