"""Portraits for users and roles, stored as files under the Ydsz Worker home."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from fastapi import Response

from ydsz.infra.agents.experts.avatar import sniff_avatar_media_type
from ydsz.infra.errors import ErrorCode, YdszError

_EXT_BY_MEDIA = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
}
_MEDIA_BY_EXT = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "gif": "image/gif",
}
_STEM = re.compile(r"[A-Za-z0-9_-]{1,64}")
_ICON = re.compile(r"[a-z0-9-]{1,32}")


def clean_avatar_icon(raw: str | None) -> str | None:
    """Return a preset icon id, or None for the built-in default."""
    if raw is None:
        return None
    value = raw.strip().lower()
    if not value:
        return None
    if not _ICON.fullmatch(value):
        raise YdszError(ErrorCode.AVATAR_INVALID, "avatar icon is invalid", status=400)
    return value


def _stem(key: str) -> str:
    stem = key.strip()
    if not _STEM.fullmatch(stem):
        raise YdszError(ErrorCode.AVATAR_INVALID, "avatar id is invalid", status=400)
    return stem


def _existing(directory: Path, stem: str) -> Path | None:
    for ext in _MEDIA_BY_EXT:
        path = directory / f"{stem}.{ext}"
        if path.is_file():
            return path
    return None


def profile_avatar_url(directory: Path, key: str, api_path: str) -> str | None:
    path = _existing(directory, _stem(key))
    if path is None:
        return None
    return f"{api_path}?v={int(path.stat().st_mtime)}"


def write_profile_avatar(directory: Path, key: str, data: bytes) -> None:
    media_type = sniff_avatar_media_type(data)
    stem = _stem(key)
    directory.mkdir(parents=True, exist_ok=True)
    delete_profile_avatar(directory, stem)
    destination = directory / f"{stem}.{_EXT_BY_MEDIA[media_type]}"
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(destination)


def read_profile_avatar(directory: Path, key: str) -> tuple[bytes, str] | None:
    path = _existing(directory, _stem(key))
    if path is None:
        return None
    return path.read_bytes(), _MEDIA_BY_EXT[path.suffix.removeprefix(".").lower()]


def delete_profile_avatar(directory: Path | AvatarNamespace, key: str) -> None:
    if isinstance(directory, AvatarNamespace):
        directory.delete(key)
        return
    stem = _stem(key)
    if not directory.is_dir():
        return
    for path in directory.glob(f"{stem}.*"):
        if path.is_file():
            path.unlink()


def avatar_response(directory: Path, key: str) -> Response:
    found = read_profile_avatar(directory, key)
    if found is None:
        raise YdszError(ErrorCode.NOT_FOUND, "avatar not uploaded")
    data, media_type = found
    return Response(
        content=data,
        media_type=media_type,
        headers={"Cache-Control": "private, max-age=60"},
    )


class AvatarNamespace:
    """Directory-backed portrait storage for one owner kind."""

    def __init__(self, root: Path, kind: str) -> None:
        self._root = root
        self.kind = kind

    @property
    def _dir(self) -> Path:
        return self._root / f"{self.kind}_avatars"

    def __truediv__(self, other: str) -> Path:
        return self._dir / other

    def __getattr__(self, name: str) -> Any:
        return getattr(self._dir, name)

    def url(self, key: str, api_path: str) -> str | None:
        return profile_avatar_url(self._dir, key, api_path)

    def write(self, key: str, data: bytes) -> None:
        write_profile_avatar(self._dir, key, data)

    def read(self, key: str) -> tuple[bytes, str] | None:
        return read_profile_avatar(self._dir, key)

    def delete(self, key: str) -> None:
        delete_profile_avatar(self._dir, key)
