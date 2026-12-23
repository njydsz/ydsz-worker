"""C5: GET /api/acp/session-modes route and managed session-mode request stamping."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from ydsz.api.routers import acp
from ydsz.infra.gateway.process.processor import GlobalProcessor


@pytest.mark.asyncio
async def test_acp_session_modes_route_returns_catalog() -> None:
    for runner in ("qwen_code", "antigravity", "deepseek_harness"):
        out = await acp.acp_session_modes(runner=runner, _user=SimpleNamespace(id=1))
        assert out["runner"] == runner
        assert isinstance(out["modes"], list)
        if out["modes"]:
            assert "id" in out["modes"][0]
    qwen = await acp.acp_session_modes(runner="qwen_code", _user=SimpleNamespace(id=1))
    assert qwen["modes"], "qwen_code ships a documented mode catalog"

    unknown = await acp.acp_session_modes(runner="  ", _user=SimpleNamespace(id=1))
    assert unknown == {"runner": "", "modes": []}


def test_managed_session_mode_stamp_sets_configurable_and_skips_craft() -> None:
    class FakeThreadRegistry:
        def __init__(self) -> None:
            self.conversation_mode: str | None = None

        def get_thread(self, _tid: str):
            return SimpleNamespace(conversation_mode=self.conversation_mode)

        def update_composer(self, _tid: str, *, conversation_mode=None, **_kw):
            self.conversation_mode = conversation_mode

    fake = SimpleNamespace(
        _thread_registry=FakeThreadRegistry(),
        _agent_manager=SimpleNamespace(
            get_row=lambda _aid: SimpleNamespace(config_json='{"kind": "managed"}'),
            get_config=lambda _aid: {"kind": "managed", "managed_runner": "qwen_code"},
        ),
    )
    req: dict = {}
    out = GlobalProcessor._stamp_managed_session_mode(
        fake,
        req,
        agent_id="a1",
        thread_id="t1",
        meta={"session_mode": "plan"},
    )
    assert out["configurable"]["acp_session_mode"] == "plan"
    # Second turn without explicit session_mode reuses stored mode on the thread.
    out2 = GlobalProcessor._stamp_managed_session_mode(
        fake,
        {},
        agent_id="a1",
        thread_id="t1",
        meta=None,
    )
    assert out2["configurable"]["acp_session_mode"] == "plan"
