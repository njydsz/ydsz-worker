"""tests/unit/test_metrics.py"""

from __future__ import annotations

from ydsz.infra.metrics import METRICS, Metrics


def test_metrics_inc_and_snapshot() -> None:
    m = Metrics()
    m.inc("messages_total")
    m.inc("messages_total", 4)
    m.inc("stream_errors_total")
    snap = m.snapshot()
    assert snap["messages_total"] == 5
    assert snap["stream_errors_total"] == 1
    assert snap["cron_runs_total"] == 0


def test_metrics_set() -> None:
    m = Metrics()
    m.set("messages_total", 3)
    assert m.snapshot()["messages_total"] == 3


def test_singleton_exists() -> None:
    snap = METRICS.snapshot()
    assert "messages_total" in snap
    # The active-agent gauge is computed from the harness registry at read
    # time, so it must not linger in the counter snapshot as a stale zero.
    assert "agent_active" not in snap


def test_avg_ms_uses_declared_pair() -> None:
    """``avg_ms(prefix)`` must match ``<prefix>_total`` / ``<prefix>_count``.

    Regression guard: the endpoint used to pass ``"agent_start"`` while the
    fields are ``agent_start_ms_*``, which raised AttributeError.
    """
    m = Metrics()
    assert m.avg_ms("agent_start_ms") == 0.0
    m.observe("agent_start_ms", 100)
    m.observe("agent_start_ms", 300)
    assert m.avg_ms("agent_start_ms") == 200.0


def test_avg_ms_unknown_name_returns_zero() -> None:
    """A renamed/missing counter must not take the whole endpoint down."""
    m = Metrics()
    assert m.avg_ms("no_such_metric") == 0.0
    assert m.avg_ms("agent_start") == 0.0  # stale prefix from before the fix
