"""Unit tests for the per-turn outcome record used by checkpoint resume."""

from __future__ import annotations

from langgraph.errors import GraphRecursionError

from ydsz.infra.gateway.process.turn import ChatTurn


def _turn(**kwargs: object) -> ChatTurn:
    return ChatTurn(
        id="turn_1",
        agent_id="a1",
        thread_id="thr_1",
        user_id=7,
        expected=None,
        **kwargs,
    )


def test_running_turn_is_not_resumable() -> None:
    turn = _turn()
    assert turn.result["status"] == "running"
    assert turn.result["can_resume"] is False


def test_successful_finish_records_done() -> None:
    turn = _turn()
    turn.finish()
    assert turn.finished is True
    assert turn.result["status"] == "done"
    assert turn.result["phase"] == "ended"
    assert turn.result["can_resume"] is False


def test_stopped_turn_is_aborted_and_never_resumable() -> None:
    turn = _turn()
    turn.stopped = True
    turn.recovery["checkpoint"] = {"id": "cp"}
    turn.recovery["manual_allowed"] = True
    turn.finish(ValueError("boom"))
    assert turn.result["status"] == "aborted"
    assert turn.result["reason"] == "user_cancelled"
    assert turn.result["can_resume"] is False


def test_failed_turn_with_checkpoint_is_resumable() -> None:
    turn = _turn()
    turn.recovery.update(manual_allowed=True, checkpoint={"id": "cp"}, scope="fp")
    turn.finish(ConnectionError("reset"))
    result = turn.result
    assert result["status"] == "failed"
    assert result["reason"] == "connection_error"
    assert result["can_resume"] is True
    assert result["_checkpoint"] == {"id": "cp"}
    assert result["_owner"] == 7
    # Private resume material never reaches the event payload.
    assert "_checkpoint" not in turn.event()["result"]
    assert turn.event()["result"]["can_resume"] is True


def test_recursion_limit_uses_limit_reached() -> None:
    turn = _turn()
    turn.recovery["recursion_limit"] = 25
    turn.finish(GraphRecursionError("recursion limit"))
    assert turn.result["status"] == "limit_reached"
    assert turn.result["reason"] == "recursion_limit"


def test_provider_status_sets_provider_error() -> None:
    turn = _turn()

    class _Resp:
        status_code = 503

    class _Exc(Exception):
        response = _Resp()

    turn.finish(_Exc("unavailable"))
    assert turn.result["status"] == "failed"
    assert turn.result["reason"] == "provider_error"
    assert turn.result["provider_status"] == 503


def test_encode_roundtrip_keeps_resume_material() -> None:
    turn = _turn()
    turn.recovery.update(manual_allowed=True, checkpoint={"id": "cp"})
    turn.finish(ConnectionError("reset"))
    import json

    decoded = json.loads(turn.encode())
    assert decoded["_checkpoint"] == {"id": "cp"}
    assert decoded["_owner"] == 7
    # The event payload strips those private keys.
    assert "_checkpoint" not in turn.event()["result"]
