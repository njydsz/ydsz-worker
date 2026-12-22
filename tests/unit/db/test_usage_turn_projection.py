"""Turn-outcome projection and ledger atomicity for checkpoint resume."""

from __future__ import annotations

import json
from pathlib import Path

from ydsz.infra.db.migrate import run_migrations
from ydsz.infra.db.pool import SqlitePool
from ydsz.infra.db.repos.agents import AgentRepo
from ydsz.infra.db.repos.threads import ThreadRepo
from ydsz.infra.db.repos.usage import UsageRepo
from ydsz.infra.db.repos.users import UserRepo


def _repos(tmp_path: Path) -> tuple[UsageRepo, ThreadRepo]:
    db = SqlitePool(tmp_path / "turn.db")
    run_migrations(db)
    uid = UserRepo(db).create(username="u", password_hash="h", role="user")
    AgentRepo(db).create(agent_id="a1", user_id=uid, name="a")
    threads = ThreadRepo(db)
    threads.insert(
        thread_id="thr_1",
        agent_id="a1",
        user_id=uid,
        channel_type="dashboard",
        session_key="sk",
    )
    return UsageRepo(db), threads


def test_record_with_turn_projects_outcome_atomically(tmp_path: Path) -> None:
    repo, threads = _repos(tmp_path)
    outcome = {"id": "turn_1", "status": "failed", "can_resume": True}
    encoded = json.dumps(outcome)
    assert threads.save_turn("thr_1", "turn_1", encoded, None) is True

    row_id = repo.record(
        agent_id="a1",
        user_id=1,
        thread_id="thr_1",
        input_tokens=4,
        output_tokens=2,
        model="m",
        turn_id="turn_1",
        outcome_json=encoded,
        expected_turn=encoded,
    )
    assert row_id > 0
    row = threads.get("thr_1")
    assert row is not None
    assert json.loads(row.last_turn_json or "{}")["status"] == "failed"


def test_record_rejects_stale_expected_turn(tmp_path: Path) -> None:
    repo, threads = _repos(tmp_path)
    first = json.dumps({"id": "turn_1"})
    second = json.dumps({"id": "turn_2"})
    assert threads.save_turn("thr_1", "turn_1", first, None) is True
    assert threads.save_turn("thr_1", "turn_2", second, first) is True

    # The first turn's late finalizer must not charge twice or clobber turn_2.
    assert (
        repo.record(
            agent_id="a1",
            user_id=1,
            thread_id="thr_1",
            input_tokens=1,
            output_tokens=1,
            turn_id="turn_1",
            outcome_json=first,
            expected_turn=first,
        )
        == 0
    )
    assert json.loads(threads.get("thr_1").last_turn_json or "{}")["id"] == "turn_2"
