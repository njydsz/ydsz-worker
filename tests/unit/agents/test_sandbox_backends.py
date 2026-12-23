"""D4 remote sandbox (CubeSandbox / E2B-compat) host integration tests."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from ydsz.config import YdszConfig
from ydsz.infra.agents.manager import AgentManager
from ydsz.infra.db.migrate import run_migrations
from ydsz.infra.db.pool import SqlitePool
from ydsz.infra.db.repos.agents import AgentRow
from ydsz.infra.db.services import build_shared_services
from ydsz.infra.utils.paths import PathLayout


def _row(
    *,
    agent_id: str = "01AGENT",
    config_json: str | None = None,
    default_model: str | None = None,
) -> AgentRow:
    return AgentRow(
        id=1,
        agent_id=agent_id,
        user_id=1,
        name="bot",
        description=None,
        persona_mbti=None,
        default_model=default_model,
        system_prompt=None,
        enabled=1,
        config_json=config_json,
        last_state=None,
        last_error=None,
        created_at=0,
        updated_at=0,
    )


@pytest.fixture
def manager(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AgentManager:
    from ydsz_harness.plugins.registry import PluginRegistry

    # Other test modules can leave tools in the process-wide plugin registry.
    monkeypatch.setattr(PluginRegistry, "_instance", None)
    paths = PathLayout(tmp_path / ".octop")
    paths.ensure_root()
    db = SqlitePool(paths.db)
    run_migrations(db)
    services = build_shared_services(db=db, paths=paths, config=YdszConfig())
    return AgentManager(repos=services.repos, paths=services.paths)


def test_cube_spec_uses_persisted_owner_and_host_connection_settings(manager: AgentManager) -> None:
    row = _row(agent_id="cube-agent")
    spec = {
        "type": "cubesandbox",
        "template": "workspace",
        "ydsz_user": "another-user",
        "ydsz_agent": "another-agent",
        "api_url": "https://untrusted.example",
        "api_key": "untrusted",
        "lock_dsn": "untrusted",
    }

    assert manager._prepare_cube_backend(spec, row) == {
        "type": "cubesandbox",
        "template": "workspace",
        "ydsz_scope": "agent",
        "ydsz_user": "1",
        "ydsz_agent": "cube-agent",
    }
    user_scoped = {**spec, "sandbox_scope": "user", "ydsz_scope": "agent"}
    assert manager._prepare_cube_backend(user_scoped, row)["ydsz_scope"] == "user"
    fixed = {**spec, "ydsz_scope": "fixed"}
    assert manager._prepare_cube_backend(fixed, row)["ydsz_scope"] == "agent"


@pytest.mark.asyncio
async def test_schedule_workspace_archive_coalesces_overlapping_calls() -> None:
    import threading as _threading

    mgr = AgentManager.__new__(AgentManager)
    mgr._archive_tasks = {}
    mgr._archive_dirty = set()

    started = _threading.Event()
    release = _threading.Event()
    calls = 0

    def archive() -> int:
        nonlocal calls
        calls += 1
        if calls == 1:
            started.set()
            assert release.wait(timeout=5)
        return calls

    backend = SimpleNamespace(archives_workspace=True, archive_workspace=archive)
    mgr._harness_manager = SimpleNamespace(
        get_agent=lambda _aid: SimpleNamespace(agent=SimpleNamespace(backend=backend))
    )

    mgr.schedule_workspace_archive("cube-agent")
    await asyncio.to_thread(started.wait, 5)
    # Triggering again while in flight marks dirty and schedules one follow-up pass.
    mgr.schedule_workspace_archive("cube-agent")
    mgr.schedule_workspace_archive("cube-agent")
    assert "cube-agent" in mgr._archive_dirty

    task = mgr._archive_tasks["cube-agent"]
    release.set()
    await task

    assert calls == 2
    assert "cube-agent" not in mgr._archive_tasks
    assert "cube-agent" not in mgr._archive_dirty


def test_workspace_archiver_unwraps_composite_default() -> None:
    mgr = AgentManager.__new__(AgentManager)
    inner = SimpleNamespace(archives_workspace=True, archive_workspace=lambda: 3)
    composite = SimpleNamespace(default=inner)
    mgr._harness_manager = SimpleNamespace(
        get_agent=lambda _aid: SimpleNamespace(agent=SimpleNamespace(backend=composite))
    )
    archiver = mgr._workspace_archiver("cube-agent")
    assert archiver is not None
    assert archiver() == 3


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("scope", "destroyed"), [("agent", True), ("user", False), ("fixed", True)]
)
async def test_delete_destroys_named_cube_sandbox_only_for_agent_scope(
    manager: AgentManager, monkeypatch: Any, scope: str, destroyed: bool
) -> None:
    """A ``named`` ref is expanded first; shared (user) sandboxes outlive the expert."""
    user_id = manager._repos.user_repo.create(username="alice", password_hash="x", role="admin")
    manager._repos.storage_backend_repo.create(
        name="cube-main",
        kind="cubesandbox",
        bucket="tpl",
        config_json=json.dumps({"sandbox_scope": scope}),
    )
    agent_id = "AGT_CUBE_DEL"
    manager._repos.agent_repo.create(
        agent_id=agent_id,
        user_id=user_id,
        name="cube-del",
        config_json=json.dumps({"backend": {"type": "named", "name": "cube-main"}}),
    )
    created: list[dict[str, Any]] = []

    class _FakeSandbox:
        def __init__(self, **kwargs: Any) -> None:
            created.append(kwargs)

        def destroy(self) -> None:
            created[-1]["destroyed"] = True

        def close(self) -> None:
            pass

    monkeypatch.setattr("ydsz_harness.backends.cube_sandbox.CubeSandbox", _FakeSandbox)
    harness_manager = MagicMock()
    harness_manager.aremove_agent = AsyncMock()
    manager._harness_manager = harness_manager

    await manager.delete(agent_id)

    assert bool(created and created[0].get("destroyed")) is destroyed
    if destroyed:
        assert created[0]["ydsz_agent"] == agent_id
        assert created[0]["ydsz_scope"] == "agent"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("lifecycle", "scope", "destroyed"),
    [
        ("ephemeral", "agent", False),
        ("persistent", "agent", True),
        ("persistent", "user", False),
    ],
)
async def test_delete_destroys_named_e2b_compat_sandbox_only_for_persistent_agent_scope(
    manager: AgentManager,
    monkeypatch: Any,
    lifecycle: str,
    scope: str,
    destroyed: bool,
) -> None:
    """Only persistent agent-scoped e2b_compat sandboxes are destroyed on expert delete."""
    from ydsz_harness.backends import e2b_compat_sandbox

    user_id = manager._repos.user_repo.create(username="bob", password_hash="x", role="admin")
    manager._repos.storage_backend_repo.create(
        name="e2b-custom",
        kind="e2b_compat",
        endpoint="https://api.example.com",
        secret_key="e2b-key",
        bucket="tpl-custom",
        config_json=json.dumps({"lifecycle": lifecycle, "sandbox_scope": scope}),
    )
    agent_id = "AGT_E2B_DEL"
    manager._repos.agent_repo.create(
        agent_id=agent_id,
        user_id=user_id,
        name="e2b-del",
        config_json=json.dumps({"backend": {"type": "named", "name": "e2b-custom"}}),
    )
    created: list[dict[str, Any]] = []

    class _FakeSandbox:
        def __init__(self, **kwargs: Any) -> None:
            created.append(kwargs)

        def destroy(self) -> None:
            created[-1]["destroyed"] = True

        def close(self) -> None:
            pass

    monkeypatch.setattr(e2b_compat_sandbox, "E2BCompatSandbox", _FakeSandbox)
    harness_manager = MagicMock()
    harness_manager.aremove_agent = AsyncMock()
    manager._harness_manager = harness_manager

    await manager.delete(agent_id)

    assert bool(created and created[0].get("destroyed")) is destroyed
    if destroyed:
        assert "api_url" not in created[0]
        assert "api_key" not in created[0]
        assert created[0]["ydsz_agent"] == agent_id
        assert created[0]["ydsz_scope"] == "agent"
        assert created[0]["ydsz_backend"] == "e2b-custom"
        assert created[0]["reuse_only"] is True


@pytest.mark.asyncio
async def test_delete_destroys_only_agent_scoped_routes_in_composite_e2b_compat(
    manager: AgentManager,
    monkeypatch: Any,
) -> None:
    """Composite backends destroy every agent-scoped persistent sandbox and keep user-scoped ones."""
    from ydsz_harness.backends import e2b_compat_sandbox

    user_id = manager._repos.user_repo.create(username="dana", password_hash="x", role="admin")
    manager._repos.storage_backend_repo.create(
        name="e2b-agent-route",
        kind="e2b_compat",
        bucket="tpl-agent",
        config_json=json.dumps({"lifecycle": "persistent", "sandbox_scope": "agent"}),
    )
    manager._repos.storage_backend_repo.create(
        name="e2b-user-route",
        kind="e2b_compat",
        bucket="tpl-user",
        config_json=json.dumps({"lifecycle": "persistent", "sandbox_scope": "user"}),
    )
    agent_id = "AGT_E2B_COMP"
    manager._repos.agent_repo.create(
        agent_id=agent_id,
        user_id=user_id,
        name="e2b-comp",
        config_json=json.dumps(
            {
                "backend": {
                    "type": "composite",
                    "default": {"type": "filesystem", "virtual_mode": True},
                    "routes": {
                        "/agent-box": {"type": "named", "name": "e2b-agent-route"},
                        "/user-box": {"type": "named", "name": "e2b-user-route"},
                    },
                }
            }
        ),
    )
    created: list[dict[str, Any]] = []

    class _FakeSandbox:
        def __init__(self, **kwargs: Any) -> None:
            created.append(kwargs)

        def destroy(self) -> None:
            created[-1]["destroyed"] = True

        def close(self) -> None:
            pass

    monkeypatch.setattr(e2b_compat_sandbox, "E2BCompatSandbox", _FakeSandbox)
    harness_manager = MagicMock()
    harness_manager.aremove_agent = AsyncMock()
    manager._harness_manager = harness_manager

    await manager.delete(agent_id)

    assert len(created) == 1
    assert created[0]["ydsz_backend"] == "e2b-agent-route"
    assert created[0]["ydsz_scope"] == "agent"
    assert created[0]["ydsz_agent"] == agent_id
    assert created[0]["reuse_only"] is True
    assert created[0]["destroyed"] is True


def test_e2b_compat_spec_strips_connection_fields_and_binds_owner(manager: AgentManager) -> None:
    row = _row(agent_id="e2b-agent")
    spec = {
        "type": "e2b_compat",
        "template": "base",
        "lifecycle": "persistent",
        "ydsz_user": "another-user",
        "ydsz_agent": "another-agent",
        "api_url": "https://untrusted.example",
        "api_key": "untrusted",
        "domain": "untrusted.example",
        "headers": {"X-Untrusted": "1"},
        "lock_dsn": "postgresql://untrusted",
    }
    assert manager._prepare_e2b_compat_backend(spec, row) == {
        "type": "e2b_compat",
        "lifecycle": "persistent",
        "template": "base",
        "ydsz_scope": "agent",
        "ydsz_user": "1",
        "ydsz_agent": "e2b-agent",
    }
    ephemeral = {**spec, "lifecycle": "ephemeral"}
    assert manager._prepare_e2b_compat_backend(ephemeral, row) == {
        "type": "e2b_compat",
        "lifecycle": "ephemeral",
        "template": "base",
    }


def test_build_harness_config_reuses_e2b_compat_backend_instance(
    manager: AgentManager,
    monkeypatch: Any,
) -> None:
    """Starting an expert reuses ws.backend so e2b_compat does not spawn two sandboxes."""
    from deepagents.backends.protocol import LsResult, ReadResult, WriteResult
    from ydsz_harness.backends import e2b_compat_sandbox

    instantiated: list[dict[str, Any]] = []

    class _FakeLiveSandbox:
        sandbox_fs = True
        virtual_mode = True
        sandbox_workspace_dir = "/workspace"

        def __init__(self, **kwargs: Any) -> None:
            instantiated.append(kwargs)

        def read(self, *args: Any, **kwargs: Any) -> Any:
            return ReadResult(error="file_not_found")

        def write(self, *args: Any, **kwargs: Any) -> Any:
            return WriteResult(path=args[0] if args else "")

        def ls(self, *args: Any, **kwargs: Any) -> Any:
            return LsResult(entries=[])

        def edit(self, *args: Any, **kwargs: Any) -> Any:
            return None

        def glob(self, *args: Any, **kwargs: Any) -> Any:
            return None

        def grep(self, *args: Any, **kwargs: Any) -> Any:
            return None

    monkeypatch.setattr(e2b_compat_sandbox, "E2BCompatSandbox", _FakeLiveSandbox)
    user_id = manager._repos.user_repo.create(username="carol", password_hash="x", role="admin")
    manager._repos.storage_backend_repo.create(
        name="e2b-live",
        kind="e2b_compat",
        endpoint="https://api.example.com",
        secret_key="e2b-key",
        bucket="tpl",
        config_json=json.dumps({"lifecycle": "ephemeral"}),
    )
    manager._repos.agent_repo.create(
        agent_id="AGT_E2B_LIVE",
        user_id=user_id,
        name="e2b-live",
        config_json=json.dumps({"backend": {"type": "named", "name": "e2b-live"}}),
    )
    row = manager._repos.agent_repo.get("AGT_E2B_LIVE")
    assert row is not None

    cfg = manager._build_harness_config(row)
    assert len(instantiated) == 1
    assert isinstance(cfg.backend, _FakeLiveSandbox)
