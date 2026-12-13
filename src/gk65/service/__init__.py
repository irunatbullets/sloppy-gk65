"""Frontend-agnostic service layer (JSON snapshots/commands + daemon)."""

from .commands import ServiceError, dispatch
from .server import ServiceServer, default_socket_path, run_daemon
from .snapshot import build_snapshot

__all__ = [
    "ServiceError",
    "ServiceServer",
    "build_snapshot",
    "default_socket_path",
    "dispatch",
    "run_daemon",
]
