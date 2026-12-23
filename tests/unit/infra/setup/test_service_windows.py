"""Tests for the Windows SCM service backend (mocked; runs on every platform).

Real SCM calls are only made by ``run_host`` on Windows; these tests stub
``subprocess`` / the win_service entry points so Linux CI covers the wiring.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from ydsz.cli.main import cli
from ydsz.infra.setup import service as service_mod
from ydsz.infra.setup import win_service
from ydsz.infra.setup.service import (
    ServiceRuntime,
    ServiceStatus,
    collect_service_status,
    detect_platform_mode,
    install_service,
    is_service_installed,
    restart_service,
    start_service,
    stop_service,
)

# ---------------------------------------------------------------------------
# sc output parsing (localised text must not matter)
# ---------------------------------------------------------------------------

_SC_QUERY_RUNNING = """
SERVICE_NAME: ydsz
        TYPE               : 10  WIN32_OWN_PROCESS
        STATE              : 4  RUNNING
                                (STOPPABLE, NOT_PAUSABLE, ACCEPTS_SHUTDOWN)
"""

_SC_QUERY_STOPPED_ZH = """服务名称: ydsz
        类型               : 10   win32_own_process
        状态               : 1  已停止
"""

_SC_QC_AUTO = """
SERVICE_NAME: ydsz
        START_TYPE         : 2   AUTO_START
"""


def test_parse_sc_query_state_running() -> None:
    assert win_service.parse_sc_query_state(_SC_QUERY_RUNNING) == "RUNNING"


def test_parse_sc_query_state_localised_stopped() -> None:
    """zh-CN prints 已停止 instead of STOPPED; the numeric code still parses."""
    assert win_service.parse_sc_query_state(_SC_QUERY_STOPPED_ZH) == "STOPPED"


def test_parse_sc_query_state_unknown_returns_none() -> None:
    assert win_service.parse_sc_query_state("no state line here") is None


def test_parse_sc_start_type_auto() -> None:
    assert win_service.parse_sc_start_type(_SC_QC_AUTO) == "auto"


def test_build_bin_path_quotes_interpreter_and_home(tmp_path: Path) -> None:
    python = tmp_path / "venv Scripts" / "python.exe"
    rendered = win_service.build_bin_path(python, home=tmp_path / ".ydsz-worker")
    assert f'"{python}"' in rendered
    assert "-m ydsz.infra.setup.win_service run" in rendered
    assert "--home" in rendered
    assert f'"{tmp_path / ".ydsz-worker"}"' in rendered


# ---------------------------------------------------------------------------
# sc wrapper helpers
# ---------------------------------------------------------------------------


def _fake_proc(
    returncode: int, stdout: str = "", stderr: str = ""
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(["sc"], returncode, stdout, stderr)


def test_query_service_installed_and_running(monkeypatch: pytest.MonkeyPatch) -> None:
    def _sc(args: list[str]) -> subprocess.CompletedProcess[str]:
        if args[:2] == ["query", "ydsz"]:
            return _fake_proc(0, stdout=_SC_QUERY_RUNNING)
        if args[:2] == ["qc", "ydsz"]:
            return _fake_proc(0, stdout=_SC_QC_AUTO)
        raise AssertionError(args)

    monkeypatch.setattr(win_service, "_run_sc", _sc)
    installed, state, enabled, detail = win_service.query_service()
    assert installed is True
    assert state == "RUNNING"
    assert enabled is True
    assert "STATE" in detail


def test_query_service_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        win_service,
        "_run_sc",
        lambda _args: _fake_proc(1, stderr="[SC] OpenService FAILED 1060"),
    )
    assert win_service.is_installed() is False


def test_install_refuses_without_admin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(win_service, "is_admin", lambda: False)
    with pytest.raises(RuntimeError, match="Administrator"):
        win_service.install_service_entry(bin_path="x")


def test_install_runs_sc_create(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(win_service, "is_admin", lambda: True)
    calls: list[list[str]] = []

    def _sc(args: list[str]) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        return _fake_proc(0)

    monkeypatch.setattr(win_service, "_run_sc", _sc)
    win_service.install_service_entry(
        bin_path='"py" -m ydsz.infra.setup.win_service run',
        account=".\\marvin",
        password="secret",
    )
    create = calls[0]
    assert create[:2] == ["create", "ydsz"]
    assert any("binPath=" in part for part in create)
    assert "obj=" in create and ".\\marvin" in create
    assert "password=" in create and "secret" in create


def test_stop_tolerates_not_running(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        win_service,
        "_run_sc",
        lambda _args: _fake_proc(1, stderr="[SC] ControlService FAILED 1062:"),
    )
    with pytest.raises(RuntimeError):
        win_service.stop_entry()
    win_service.stop_entry(tolerate_not_running=True)  # no raise


# ---------------------------------------------------------------------------
# service.py wiring for mode="windows"
# ---------------------------------------------------------------------------


def _runtime(**overrides: Any) -> ServiceRuntime:
    base: dict[str, Any] = {
        "mode": "windows",
        "host": "127.0.0.1",
        "port": 8088,
        "home": Path("/tmp/ydsz-home"),
        "ydsz_bin": Path("/tmp/ydsz"),
        "run_as_user": "marvin",
        "scope": "user",
    }
    base.update(overrides)
    return ServiceRuntime(**base)  # type: ignore[arg-type]


def test_detect_platform_mode_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service_mod.platform, "system", lambda: "Windows")
    assert detect_platform_mode() == "windows"


def test_is_service_installed_delegates_to_win_service(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    monkeypatch.setattr(win_service, "is_installed", lambda name="ydsz": seen.append(name) or True)
    assert is_service_installed("windows") is True
    assert seen == ["ydsz"]


def test_unit_path_rejects_windows(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no unit file"):
        service_mod.unit_path("windows", scope="user")


def test_install_service_windows_passes_bin_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    captured: dict[str, Any] = {}

    def _install(*args: Any, **kwargs: Any) -> None:
        captured["args"] = args
        captured.update(kwargs)

    monkeypatch.setattr(win_service, "install_service_entry", _install)
    runtime = _runtime(home=tmp_path)
    assert install_service(runtime) is True
    assert captured["args"] == ("ydsz",)
    assert captured["bin_path"].startswith('"')
    assert "-m ydsz.infra.setup.win_service run" in captured["bin_path"]
    assert "--home" in captured["bin_path"]
    assert f"{tmp_path}" in captured["bin_path"]


def test_start_stop_restart_call_sc_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, ...]] = []
    monkeypatch.setattr(
        win_service, "start_entry", lambda name="ydsz": calls.append(("start", name))
    )
    monkeypatch.setattr(
        win_service,
        "stop_entry",
        lambda name="ydsz", tolerate_not_running=False: calls.append(("stop", name)),
    )
    monkeypatch.setattr(service_mod, "_wait_for_startup", lambda: None)
    monkeypatch.setattr(service_mod, "_wait_for_stop", lambda _rt: None)
    monkeypatch.setattr(win_service, "is_installed", lambda name="ydsz": True)
    monkeypatch.setattr(service_mod, "install_service", lambda rt, force=False: True)

    runtime = _runtime()
    start_service(runtime)
    stop_service(runtime)
    restart_service(runtime)
    assert calls == [("start", "ydsz"), ("stop", "ydsz"), ("stop", "ydsz"), ("start", "ydsz")]


def test_collect_service_status_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        win_service,
        "query_service",
        lambda name="ydsz": (True, "RUNNING", True, "STATE : 4 RUNNING"),
    )
    status = collect_service_status(_runtime(), check_health=False)
    assert status.mode == "windows"
    assert status.installed is True
    assert status.active is True
    assert status.enabled is True


# ---------------------------------------------------------------------------
# CLI surface
# ---------------------------------------------------------------------------


def test_cli_service_status_shows_scm_descriptor(monkeypatch: pytest.MonkeyPatch) -> None:
    import ydsz.cli.commands.service as service_cmd

    monkeypatch.setattr(service_cmd, "build_runtime", lambda **kw: _runtime())
    monkeypatch.setattr(
        service_cmd,
        "collect_service_status",
        lambda rt, check_health=True, health_retries=1, health_delay_seconds=1.5: ServiceStatus(
            mode="windows",
            installed=True,
            active=True,
            enabled=True,
            detail="STATE : 4 RUNNING",
            health_ok=True,
            health_detail="{'ok': true}",
        ),
    )
    runner = CliRunner()
    result = runner.invoke(cli, ["service", "status"])
    assert result.exit_code == 0, result.output
    assert "service: ydsz (Windows SCM)" in result.output


def test_cli_service_help_mentions_windows() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["service", "--help"])
    assert result.exit_code == 0
    assert "Windows" in result.output


@pytest.mark.skipif(os.name != "nt", reason="real SCM service creation needs Windows")
def test_windows_real_scm_roundtrip(tmp_path: Path) -> None:
    """Manual-grade smoke test: create/query/delete the SCM service.

    Runs only on Windows. Requires an elevated prompt; skipped otherwise.
    """
    if not win_service.is_admin():
        pytest.skip("needs Administrator to create a service")
    home = tmp_path / ".ydsz-worker"
    win_service.install_service_entry(
        bin_path=win_service.build_bin_path(Path(sys.executable), home=home)
    )
    try:
        installed, state, enabled, _detail = win_service.query_service()
        assert installed is True
        assert enabled is True
        assert state in {"STOPPED", "START_PENDING", "RUNNING"}
    finally:
        win_service._run_sc(["delete", win_service.SERVICE_NAME])
