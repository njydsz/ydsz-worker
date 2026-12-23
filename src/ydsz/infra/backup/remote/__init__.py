"""Pluggable remote backup engine (WebDAV / COS / S3; Dropbox stub)."""

from __future__ import annotations

# Register providers as a side effect of importing the package.
from ydsz.infra.backup.remote.engine import RemoteBackupEngine
from ydsz.infra.backup.remote.providers import s3 as _s3  # noqa: F401, E402
from ydsz.infra.backup.remote.providers import webdav as _webdav  # noqa: F401, E402
from ydsz.infra.backup.remote.registry import get_provider, register_provider
from ydsz.infra.backup.remote.resolve import (
    BACKUP_REMOTE_BACKEND_NAME,
    provider_from_backend,
    remote_summary,
    resolve_remote_engine,
)
from ydsz.infra.backup.remote.types import (
    BACKUP_REMOTE_KINDS,
    MirrorResult,
    MirrorStatus,
    RemoteBackupProvider,
    RemoteObject,
)

__all__ = [
    "BACKUP_REMOTE_BACKEND_NAME",
    "BACKUP_REMOTE_KINDS",
    "MirrorResult",
    "MirrorStatus",
    "RemoteBackupEngine",
    "RemoteBackupProvider",
    "RemoteObject",
    "get_provider",
    "provider_from_backend",
    "register_provider",
    "remote_summary",
    "resolve_remote_engine",
]
