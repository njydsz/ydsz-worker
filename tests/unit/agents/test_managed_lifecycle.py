"""C4: managed expert lifecycle in AgentManager (create / harness config / update)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest

from ydsz.config import YdszConfig
from ydsz.infra.agents.manager import AgentCreateSpec, AgentManager
from ydsz.infra.db.migrate import run_migrations
from ydsz.infra.db.pool import SqlitePool
from ydsz.infra.db.services import build_shared_services
from ydsz.infra.utils.paths import PathLayout


@pytest.fixture
def manager(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    from ydsz_harness.plugins.registry import PluginRegistry

    monkeypatch.setattr(PluginRegistry, "_instance", None)
    paths = PathLayout(tmp_path / ".ydsz-worker")
    paths.ensure_root()
    db = SqlitePool(paths.db)
    run_migrations(db)
    services = build_shared_services(db=db, paths=paths, config=YdszConfig())
    mgr = AgentManager(repos=services.repos, paths=services.paths)
    monkeypatch.setattr(mgr, "_start_agent", AsyncMock(return_value=None))
    yield mgr
    db.close()


@pytest.mark.asyncio
async def test_managed_create_config_and_update_preserve_binding(
    manager: AgentManager, tmp_path: Path
) -> None:
    uid = manager._repos.user_repo.create(username="carol", password_hash="x", role="user")
    ws_dir = tmp_path / "managed-ws"
    ws_dir.mkdir()
    spec = AgentCreateSpec(
        name="mgd",
        user_id=uid,
        kind="managed",
        config={
            "managed_runner": "qwen_code",
            "managed_session_mode": "plan",
            "managed_permission_mode": "ask",
            "workspace_dir": str(ws_dir),
        },
    )
    row = await manager.create(spec)
    assert row.kind == "managed"

    cfg = manager.get_config(row.agent_id)
    assert cfg.get("managed_runner") == "qwen_code"

    hcfg = manager._build_harness_config(row)
    assert hcfg.managed_runner == "qwen_code"
    assert hcfg.bootstrap_enabled is False
    assert hcfg.acp_delegate_enabled is False

    updated = await manager.update(
        row.agent_id,
        config_json=json.dumps({"description": "new desc"}, ensure_ascii=False),
    )
    ucfg = json.loads(updated.config_json or "{}")
    assert ucfg.get("managed_runner") == "qwen_code"
    assert ucfg.get("managed_session_mode") == "plan"
