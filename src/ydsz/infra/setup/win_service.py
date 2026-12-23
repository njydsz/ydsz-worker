"""Windows SCM backend for ``ydsz-worker service`` (no pywin32 dependency).

Two pieces live here:

* installer helpers that drive ``sc.exe`` (create/config/start/stop/query) and
  parse its output.  ``sc`` prints localised text, so the parser only trusts
  the numeric ``STATE`` / ``START_TYPE`` codes.
* :func:`run_host` — the process entry point the Service Control Manager
  launches.  It implements the ServiceMain / control-handler protocol against
  ``advapi32`` via ``ctypes``, runs :func:`ydsz.launch.run_foreground` in a
  worker thread, and exits when the SCM asks it to stop.

Kept free of imports from :mod:`ydsz.infra.setup.service` so the POSIX module
can depend on this one without a cycle.
"""

from __future__ import annotations

import argparse
import asyncio
import ctypes
import logging
import os
import re
import subprocess
import sys
import threading
from contextlib import suppress
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

SERVICE_NAME = "ydsz"
DISPLAY_NAME = "Ydsz Worker"

SERVICE_WIN32_OWN_PROCESS = 0x00000010
SERVICE_ACCEPT_STOP = 0x00000001
SERVICE_CONTROL_STOP = 0x00000001
SERVICE_CONTROL_INTERROGATE = 0x00000004
SERVICE_CONTROL_PRESHUTDOWN = 0x0000000B

SERVICE_STOPPED = 0x00000001
SERVICE_START_PENDING = 0x00000002
SERVICE_STOP_PENDING = 0x00000003
SERVICE_RUNNING = 0x00000004
SERVICE_CONTINUE_PENDING = 0x00000005
SERVICE_PAUSE_PENDING = 0x00000006
SERVICE_PAUSED = 0x00000007

_STATE_NAMES = {
    SERVICE_STOPPED: "STOPPED",
    SERVICE_START_PENDING: "START_PENDING",
    SERVICE_STOP_PENDING: "STOP_PENDING",
    SERVICE_RUNNING: "RUNNING",
    SERVICE_CONTINUE_PENDING: "CONTINUE_PENDING",
    SERVICE_PAUSE_PENDING: "PAUSE_PENDING",
    SERVICE_PAUSED: "PAUSED",
}

# sc qc START_TYPE codes: 0 boot, 1 system, 2 auto, 3 demand, 4 disabled.
_AUTO_START = 2
_DEMAND_START = 3
_DISABLED = 4

# Field labels are English on most systems but localise on some (zh-CN
# prints ``状态``); the numeric code is stable everywhere.
_STATE_CODE_RE = re.compile(r"^\s*(?:STATE|状态)\s*:\s*(?P<code>\d+)", re.MULTILINE | re.IGNORECASE)
_START_TYPE_CODE_RE = re.compile(
    r"^\s*(?:START_TYPE|启动类型)\s*:\s*(?P<code>\d+)", re.MULTILINE | re.IGNORECASE
)

NO_ERROR = 0
_STOP_WAIT_SECONDS = 30.0
# Budget for the serve thread to reach run_foreground before ServiceMain gives up.
_STARTED_TIMEOUT_SECONDS = 60.0


def parse_sc_query_state(stdout: str) -> str | None:
    """Return the SCM state name from ``sc query`` output, or ``None``.

    Only the numeric code is trusted; the trailing word is localised by the
    OS (e.g. "运行中" on zh-CN), so it is never matched directly.
    """
    match = _STATE_CODE_RE.search(stdout)
    if match is None:
        return None
    return _STATE_NAMES.get(int(match.group("code")), f"STATE_{match.group('code')}")


def parse_sc_start_type(stdout: str) -> str | None:
    """Return the ``sc qc`` start type as ``auto`` / ``demand`` / ``disabled``."""
    match = _START_TYPE_CODE_RE.search(stdout)
    if match is None:
        return None
    code = int(match.group("code"))
    if code == _AUTO_START:
        return "auto"
    if code == _DEMAND_START:
        return "demand"
    if code == _DISABLED:
        return "disabled"
    return "boot/system"


def build_bin_path(python: Path, *, home: Path | None = None) -> str:
    """Render the ``binPath=`` value passed to ``sc create``.

    The interpreter path is quoted because venv locations commonly contain
    spaces (``C:\\Users\\First Last\\.ydsz-worker\\venv\\Scripts\\python.exe``).
    ``subprocess`` (no shell) quotes the whole argv element again, which is
    exactly what ``sc.exe`` expects for values with embedded quotes.
    """
    parts = [f'"{python}"', "-m", "ydsz.infra.setup.win_service", "run"]
    if home is not None:
        parts += ["--home", f'"{home}"']
    return " ".join(parts)


def is_admin() -> bool:
    """True when the current process is elevated (Windows only)."""
    if sys.platform != "win32":
        return False
    windll = getattr(ctypes, "windll", None)
    shell32 = getattr(windll, "shell32", None) if windll is not None else None
    if shell32 is None:
        return False
    try:
        return bool(shell32.IsUserAnAdmin())
    except AttributeError:
        return False


def _run_sc(args: list[str]) -> subprocess.CompletedProcess[str]:
    # NOCA:DangerousSubprocessUseAudit(argv list with shell=False; sc.exe service management)
    # ``sc.exe`` writes in the system ANSI code page (GBK on zh-CN), not UTF-8;
    # decoding as UTF-8 raises inside subprocess's reader thread.
    encoding = "mbcs" if sys.platform == "win32" else "utf-8"
    return subprocess.run(
        ["sc", *args],
        capture_output=True,
        text=True,
        encoding=encoding,
        errors="replace",
        check=False,
    )


def _sc_failure(proc: subprocess.CompletedProcess[str], action: str) -> RuntimeError:
    detail = (proc.stderr or proc.stdout or "").strip()
    return RuntimeError(f"sc {action} failed: {detail or 'unknown error'}")


def query_service(name: str = SERVICE_NAME) -> tuple[bool, str | None, bool | None, str]:
    """Return ``(installed, state, enabled, detail)`` for the SCM service."""
    query = _run_sc(["query", name])
    if query.returncode != 0:
        return False, None, None, (query.stderr or query.stdout).strip()
    installed = True
    state = parse_sc_query_state(query.stdout)
    detail = "\n".join(line for line in query.stdout.splitlines() if line.strip())

    config = _run_sc(["qc", name])
    enabled: bool | None = None
    if config.returncode == 0:
        start_type = parse_sc_start_type(config.stdout)
        if start_type is not None:
            enabled = start_type in {"auto", "boot/system"}
    return installed, state, enabled, detail


def is_installed(name: str = SERVICE_NAME) -> bool:
    return query_service(name)[0]


def install_service_entry(
    name: str = SERVICE_NAME,
    *,
    bin_path: str,
    display_name: str = DISPLAY_NAME,
    account: str | None = None,
    password: str | None = None,
) -> None:
    """Create the SCM service (auto-start). Raises ``RuntimeError`` on failure."""
    if not is_admin():
        raise RuntimeError(
            "installing a Windows service requires an Administrator prompt — "
            "re-run from an elevated terminal"
        )
    args = ["create", name, f"binPath= {bin_path}", "start=", "auto"]
    if account:
        args += ["obj=", account]
        if password:
            args += ["password=", password]
    proc = _run_sc(args)
    if proc.returncode != 0:
        raise _sc_failure(proc, "create")
    description = _run_sc(["description", name, display_name])
    if description.returncode != 0:
        logger.warning(
            "sc description failed (service was created): %s",
            (description.stderr or description.stdout).strip(),
        )


def start_entry(name: str = SERVICE_NAME) -> None:
    proc = _run_sc(["start", name])
    if proc.returncode != 0:
        raise _sc_failure(proc, "start")


def stop_entry(name: str = SERVICE_NAME, *, tolerate_not_running: bool = False) -> None:
    proc = _run_sc(["stop", name])
    if proc.returncode != 0:
        # 1062 = ERROR_SERVICE_NOT_ACTIVE; restarting a stopped service is a
        # no-op stop, not an error.
        if tolerate_not_running and "1062" in (proc.stdout + proc.stderr):
            return
        raise _sc_failure(proc, "stop")


if sys.platform == "win32":
    from ctypes import wintypes

    class SERVICE_STATUS(ctypes.Structure):
        _fields_ = [
            ("dwServiceType", wintypes.DWORD),
            ("dwCurrentState", wintypes.DWORD),
            ("dwControlsAccepted", wintypes.DWORD),
            ("dwWin32ExitCode", wintypes.DWORD),
            ("dwServiceSpecificExitCode", wintypes.DWORD),
            ("dwCheckPoint", wintypes.DWORD),
            ("dwWaitHint", wintypes.DWORD),
        ]

    _HANDLER_FN = ctypes.WINFUNCTYPE(
        ctypes.c_int, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.LPVOID
    )
    _SERVICE_MAIN_FN = ctypes.WINFUNCTYPE(None, wintypes.DWORD, ctypes.POINTER(wintypes.LPWSTR))

    class SERVICE_TABLE_ENTRYW(ctypes.Structure):
        _fields_ = [
            ("lpServiceName", wintypes.LPWSTR),
            # The WINFUNCTYPE class itself as the field type lets ctypes accept
            # the callback instance directly (no cast needed).
            ("lpServiceProc", _SERVICE_MAIN_FN),
        ]

    _advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    _register_ctrl_handler = _advapi32.RegisterServiceCtrlHandlerExW
    _register_ctrl_handler.argtypes = [
        wintypes.LPCWSTR,
        _HANDLER_FN,
        wintypes.LPVOID,
    ]
    _register_ctrl_handler.restype = wintypes.SC_HANDLE
    _set_service_status = _advapi32.SetServiceStatus
    _set_service_status.argtypes = [wintypes.SC_HANDLE, ctypes.POINTER(SERVICE_STATUS)]
    _set_service_status.restype = wintypes.BOOL
    _dispatch_table = _advapi32.StartServiceCtrlDispatcherW
    _dispatch_table.argtypes = [ctypes.POINTER(SERVICE_TABLE_ENTRYW)]
    _dispatch_table.restype = wintypes.BOOL

    class _ServiceState:
        """Mutable host state shared between SCM callbacks and serve thread."""

        def __init__(self) -> None:
            self.status = SERVICE_STATUS()
            self.handle: int = 0
            self.thread: threading.Thread | None = None
            # ``started`` = serve thread entered run_foreground; ``exited`` = it returned.
            # Distinct from each other so a *long-running* server is never mistaken
            # for a startup failure (the old single ``ready`` flag fired only on
            # exit, which made ServiceMain time out after 60s and report STOPPED).
            self.started = threading.Event()
            self.exited = threading.Event()
            self.stop = threading.Event()
            self.exit_code = 0
            # Serialises status transitions between ServiceMain / handler / serve thread.
            self.lock = threading.Lock()
            # Keep ctypes callback objects alive for the lifetime of the service.
            self.handler_ref: object = None
            self.service_main_ref: object = None

    def _report_locked(state: _ServiceState, current_state: int, *, wait_hint: int = 0) -> None:
        """SetServiceStatus without taking ``state.lock`` (caller must hold it)."""
        state.status.dwCurrentState = current_state
        state.status.dwControlsAccepted = (
            SERVICE_ACCEPT_STOP if current_state == SERVICE_RUNNING else 0
        )
        state.status.dwWaitHint = wait_hint
        state.status.dwCheckPoint = 0 if current_state != SERVICE_STOP_PENDING else 1
        if not _set_service_status(state.handle, ctypes.byref(state.status)):
            logger.warning("SetServiceStatus(%d) failed", current_state)

    def _report(state: _ServiceState, current_state: int, *, wait_hint: int = 0) -> None:
        with state.lock:
            _report_locked(state, current_state, wait_hint=wait_hint)

    def _announce_crashed(state: _ServiceState) -> None:
        """Report a crashed server exactly once, whatever thread noticed it first."""
        with state.lock:
            if state.status.dwCurrentState in (SERVICE_STOP_PENDING, SERVICE_STOPPED):
                return  # the stop path already reported
            state.status.dwWin32ExitCode = state.exit_code or 1
            _report_locked(state, SERVICE_STOP_PENDING, wait_hint=int(_STOP_WAIT_SECONDS * 1000))
            _report_locked(state, SERVICE_STOPPED)

    async def _run_with_shutdown(
        host: str | None,
        port: int | None,
        home: Path | None,
        thread_stop: threading.Event,
        state: _ServiceState,
    ) -> None:
        from ydsz.launch import run_foreground

        shutdown = asyncio.Event()

        async def _watch_stop() -> None:
            while not thread_stop.is_set():
                await asyncio.sleep(0.1)
            shutdown.set()

        watcher = asyncio.create_task(_watch_stop(), name="scm-stop-watch")
        try:
            await run_foreground(
                host=host,
                port=port,
                reload=False,
                workers=1,
                log_level=None,
                ssl_certfile=None,
                ssl_keyfile=None,
                shutdown_event=shutdown,
            )
        finally:
            watcher.cancel()
            with suppress(asyncio.CancelledError):
                await watcher

    def _serve_loop(
        host: str | None,
        port: int | None,
        home: Path | None,
        thread_stop: threading.Event,
        state: _ServiceState,
    ) -> None:
        if home is not None:
            os.environ["YDSZ_HOME"] = str(home)
        state.started.set()
        try:
            asyncio.run(_run_with_shutdown(host, port, home, thread_stop, state))
        except BaseException:
            logger.exception("ydsz Windows service host crashed")
            state.exit_code = 1
        finally:
            state.exited.set()
            if state.exit_code != 0:
                # Died while (or after) running: tell the SCM instead of leaving it
                # looking at a RUNNING service that no longer exists.
                _announce_crashed(state)

    def _build_callbacks(
        state: _ServiceState,
        *,
        host: str | None,
        port: int | None,
        home: Path | None,
    ) -> tuple[Any, Any]:
        """Create the ServiceMain / control-handler pair for ``state``.

        Extracted from :func:`run_host` so tests can drive the state machine
        (START_PENDING → RUNNING → STOP_PENDING → STOPPED) without a live SCM.
        """

        def service_main(_argc: int, _argv: object) -> None:
            _report(state, SERVICE_START_PENDING)
            thread = threading.Thread(
                target=_serve_loop,
                args=(host, port, home, state.stop, state),
                name="ydsz-serve",
                daemon=True,
            )
            state.thread = thread
            thread.start()
            if not state.started.wait(_STARTED_TIMEOUT_SECONDS):
                logger.error("ydsz server thread never started; reporting stopped")
                state.exit_code = 1
                _announce_crashed(state)
                return
            with state.lock:
                if state.exit_code != 0:
                    # Crashed during startup, before we could report RUNNING.
                    logger.error("ydsz server crashed during startup; reporting stopped")
                    state.status.dwWin32ExitCode = state.exit_code
                    _report_locked(state, SERVICE_STOPPED)
                    return
                _report_locked(state, SERVICE_RUNNING)

        def control_handler(control: int, _event_type: int, _data: object, _ctx: object) -> int:
            if control in (SERVICE_CONTROL_STOP, SERVICE_CONTROL_PRESHUTDOWN):
                if state.status.dwCurrentState in (SERVICE_STOP_PENDING, SERVICE_STOPPED):
                    return NO_ERROR
                _report(state, SERVICE_STOP_PENDING, wait_hint=int(_STOP_WAIT_SECONDS * 1000))
                state.stop.set()
                thread = state.thread
                if thread is not None:
                    thread.join(timeout=_STOP_WAIT_SECONDS)
                    if thread.is_alive():
                        logger.error("server thread did not exit; reporting stopped anyway")
                _report(state, SERVICE_STOPPED)
                return NO_ERROR
            if control == SERVICE_CONTROL_INTERROGATE:
                _report(state, state.status.dwCurrentState)
            return NO_ERROR

        return service_main, control_handler

    def run_host(
        *,
        host: str | None = None,
        port: int | None = None,
        home: Path | None = None,
    ) -> int:
        """Service process entry point: blocks until the SCM stops the service."""
        if sys.platform != "win32":
            raise RuntimeError("the Windows service host only runs on Windows")
        state = _ServiceState()
        state.status.dwServiceType = SERVICE_WIN32_OWN_PROCESS

        service_main, control_handler = _build_callbacks(state, host=host, port=port, home=home)
        state.handler_ref = _HANDLER_FN(control_handler)
        state.service_main_ref = _SERVICE_MAIN_FN(service_main)
        handle = _register_ctrl_handler(SERVICE_NAME, state.handler_ref, None)
        if not handle:
            logger.error("RegisterServiceCtrlHandlerEx failed (%d)", ctypes.get_last_error())
            return 1
        state.handle = int(handle)

        table = (SERVICE_TABLE_ENTRYW * 1)()
        table[0].lpServiceName = SERVICE_NAME
        table[0].lpServiceProc = state.service_main_ref
        if not _dispatch_table(table):
            logger.error(
                "StartServiceCtrlDispatcher failed (%d) — is this process started by the SCM?",
                ctypes.get_last_error(),
            )
            return 1
        return state.exit_code

else:

    def run_host(
        *,
        host: str | None = None,
        port: int | None = None,
        home: Path | None = None,
    ) -> int:
        raise RuntimeError("the Windows service host only runs on Windows")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ydsz-worker-windows-service")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run", help="Serve HTTP under the SCM.")
    run_parser.add_argument("--host", default=None)
    run_parser.add_argument("--port", type=int, default=None)
    run_parser.add_argument("--home", type=Path, default=None)
    args = parser.parse_args(argv)
    if args.command == "run":
        try:
            return run_host(host=args.host, port=args.port, home=args.home)
        except RuntimeError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
