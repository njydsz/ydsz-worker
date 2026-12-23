"""Tests for the launch shutdown-event seam used by the Windows SCM host."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from ydsz.launch import _serve_until_done


def _server(serve: Any) -> Any:
    return SimpleNamespace(serve=serve)


@pytest.mark.asyncio
async def test_shutdown_event_returns_and_cancels_servers() -> None:
    started = asyncio.Event()

    async def _serve() -> None:
        started.set()
        await asyncio.Event().wait()  # stand-in for a long-running uvicorn loop

    event = asyncio.Event()
    task = asyncio.create_task(_serve_until_done([_server(_serve)], event))
    await started.wait()
    event.set()
    await asyncio.wait_for(task, timeout=5)


@pytest.mark.asyncio
async def test_server_failure_propagates() -> None:
    async def _boom() -> None:
        raise RuntimeError("uvicorn died")

    with pytest.raises(RuntimeError, match="uvicorn died"):
        await _serve_until_done([_server(_boom)], None)


@pytest.mark.asyncio
async def test_without_event_waits_for_server_exit() -> None:
    finished = False

    async def _serve() -> None:
        nonlocal finished
        await asyncio.sleep(0.01)
        finished = True

    await _serve_until_done([_server(_serve)], None)
    assert finished is True
