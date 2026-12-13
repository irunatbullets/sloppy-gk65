"""Launcher for the Quickshell (Dux/QML) frontend.

Runs the Python service daemon as a child process, then loads
``libdux-qt-base.so.0`` (the Dux Labs Quickshell fork, built as a
shared library) via ctypes and runs our QML config in-process under
this program's name — no ``qs`` binary required. The QML frontend
talks to the daemon over its Unix socket; see ``gk65.service`` and
``docs/development/architecture.md``.

Usage (from a source checkout)::

    gk65-quickshell [--backend mock|hardware] [--socket PATH]
                    [--no-daemon] [-- SQS_ARGS...]

Without ``--no-daemon`` the daemon owns the physical keyboard; pass
``--no-daemon`` to connect to an already-running ``gk65.service``.
"""

from __future__ import annotations

import argparse
import ctypes
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable

from .service.server import default_socket_path

DUX_QT_BASE_LIBRARY = "libdux-qt-base.so.0"


def find_qml_config(explicit_path: str | None = None) -> Path:
    """Locate ``shell.qml`` (explicit arg, env override, or in-tree)."""
    if explicit_path:
        return Path(explicit_path)
    env_path = os.environ.get("GK65_QML_CONFIG")
    if env_path:
        return Path(env_path)
    # src/gk65/quickshell_app.py -> repo root is two levels up.
    return Path(__file__).resolve().parent.parent.parent / "quickshell" / "shell.qml"


def build_qs_argv(
    config_path: Path, program: str | None = None, extra_args: list[str] | None = None
) -> list[str]:
    """Command line for ``dqb_main``: same shape as the ``qs`` CLI."""
    return [program or sys.argv[0], "-p", str(config_path), *(extra_args or [])]


def load_dux_qt_base() -> Any:
    """Load libdux-qt-base via ctypes (no compiler or headers needed)."""
    try:
        library = ctypes.CDLL(DUX_QT_BASE_LIBRARY)
    except OSError as exc:
        raise RuntimeError(
            f"could not load {DUX_QT_BASE_LIBRARY}: {exc}. "
            "Install dux-qt-base (Dux Labs Qt Quick runtime) to run "
            "the Quickshell frontend."
        ) from exc
    library.dqb_main.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_char_p)]
    library.dqb_main.restype = ctypes.c_int
    return library


def run_dux_qt_base(
    library: Any, argv: list[str], *, reset_signals: bool = True
) -> int:
    """Call ``dqb_main`` (blocks until the shell exits).

    Python installs its own SIGINT handler, which does not run while a
    ctypes call is in flight; restoring the default disposition lets
    Ctrl+C / SIGTERM stop the shell (per the Dux wrapper docs).
    """
    if reset_signals:
        signal.signal(signal.SIGINT, signal.SIG_DFL)
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
    encoded = [arg.encode() for arg in argv]
    c_argv = (ctypes.c_char_p * (len(encoded) + 1))(*encoded, None)
    return int(library.dqb_main(len(encoded), c_argv))


def start_daemon(
    socket_path: str,
    backend_name: str | None,
    *,
    popen: Callable[..., Any] = subprocess.Popen,
    timeout_seconds: float = 10.0,
) -> Any:
    """Spawn ``gk65.service`` and wait until its socket accepts."""
    command = [sys.executable, "-m", "gk65.service", "--socket", socket_path]
    if backend_name:
        command += ["--backend", backend_name]
    # The daemon is a fresh interpreter: make sure it can import gk65
    # even when launched from a source tree without an install.
    env = dict(os.environ)
    package_parent = str(Path(__file__).resolve().parent.parent)
    existing_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{package_parent}:{existing_pythonpath}" if existing_pythonpath else package_parent
    )
    process = popen(command, env=env)
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if os.path.exists(socket_path):
            return process
        if process.poll() is not None:
            raise RuntimeError(
                f"gk65.service exited early with code {process.returncode}: {' '.join(command)}"
            )
        time.sleep(0.05)
    stop_daemon(process)
    raise RuntimeError(f"timed out waiting for daemon socket {socket_path}")


def stop_daemon(process: Any | None) -> None:
    if process is None:
        return
    try:
        process.terminate()
        process.wait(timeout=5)
    except Exception:
        try:
            process.kill()
        except Exception:
            pass


def main(
    argv: list[str] | None = None,
    *,
    load_library: Callable[[], Any] = load_dux_qt_base,
    spawn_daemon: Callable[..., Any] = start_daemon,
) -> int:
    parser = argparse.ArgumentParser(
        prog="gk65-quickshell",
        description="Run the Quickshell/QML frontend for the GK65 editor "
        "(daemon + dux-qt-base). Extra args after -- go to the QML runtime.",
    )
    parser.add_argument("--backend", choices=["mock", "hardware"], default=None)
    parser.add_argument(
        "--socket",
        default=os.environ.get("GK65_QS_SOCKET") or default_socket_path(),
        help="unix socket shared with the service daemon",
    )
    parser.add_argument(
        "--config", default=None, help="path to shell.qml (default: in-tree quickshell/)"
    )
    parser.add_argument(
        "--no-daemon",
        action="store_true",
        help="do not spawn gk65.service; connect to one already running",
    )
    parser.add_argument("--version", action="store_true", help="print library versions and exit")
    args, extra_args = parser.parse_known_args(argv)

    if args.version:
        library = load_library()
        library.dqb_version.restype = ctypes.c_char_p
        library.dqb_git_revision.restype = ctypes.c_char_p
        version = library.dqb_version().decode()
        revision = library.dqb_git_revision().decode()
        print(f"dux-qt-base {version} ({revision})")
        return 0

    config_path = find_qml_config(args.config)
    if not config_path.is_file():
        parser.error(f"QML config not found: {config_path}")

    # Point the QML ServiceClient at the same socket the daemon serves.
    os.environ["GK65_QS_SOCKET"] = args.socket

    daemon_process = None
    if not args.no_daemon:
        daemon_process = spawn_daemon(args.socket, args.backend)
    try:
        library = load_library()
        return run_dux_qt_base(library, build_qs_argv(config_path, extra_args=extra_args))
    finally:
        stop_daemon(daemon_process)


if __name__ == "__main__":
    sys.exit(main())
