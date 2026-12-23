"""Remote desktop domain helpers and desktop-shell ownership flags."""

from __future__ import annotations

import os

from ydsz.infra.desktop.setup import DesktopStatus, desktop_status, desktop_supported

_DESKTOP_SHELL_ENV = "YDSZ_DESKTOP_SHELL"
_SHELL_SHUTDOWN_STDIN_ENV = "YDSZ_SHELL_SHUTDOWN_STDIN"

# Shell-owned keys that the ``~/.ydsz-worker/env`` file and ``/api/envs`` must
# never override: they control process identity, bind address, and updates.
SHELL_OWNED_ENV_KEYS = frozenset(
    {
        "YDSZ_DESKTOP_SHELL",
        "YDSZ_SHELL_SHUTDOWN_STDIN",
        "YDSZ_DESKTOP",
        "YDSZ_GREEN_PACKAGES",
        "YDSZ_BIND_HOST",
        "YDSZ_PORT",
        "YDSZ_HOME",
        "PYTHONNOUSERSITE",
    }
)

# Product decisions the desktop shell makes on the user's behalf. They stay
# ordinary user-settable variables everywhere else, but a persisted env file
# must not flip them back while the shell runs.
SHELL_POLICY_ENV_KEYS = frozenset({"YDSZ_REQUIRE_SETUP_PASSWORD"})


def desktop_shell_enabled() -> bool:
    """Return true when this process is the desktop-hosted sidecar."""
    raw = (os.environ.get(_DESKTOP_SHELL_ENV) or "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def shell_shutdown_stdin_enabled() -> bool:
    """Return true when closing stdin should trigger graceful server shutdown."""
    raw = (os.environ.get(_SHELL_SHUTDOWN_STDIN_ENV) or "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def shell_owned_env_key(key: str) -> bool:
    """Return true when ``key`` is pinned by the desktop shell for this process."""
    if key in SHELL_OWNED_ENV_KEYS:
        return True
    return desktop_shell_enabled() and key in SHELL_POLICY_ENV_KEYS


__all__ = [
    "DesktopStatus",
    "SHELL_OWNED_ENV_KEYS",
    "SHELL_POLICY_ENV_KEYS",
    "desktop_shell_enabled",
    "desktop_status",
    "desktop_supported",
    "shell_owned_env_key",
    "shell_shutdown_stdin_enabled",
]
