"""``python -m gk65.service`` entry point for the socket daemon."""

from __future__ import annotations

import argparse
import sys

from .server import default_socket_path, run_daemon


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gk65-service",
        description="Serve the GK65 AppController over a Unix socket "
        "(JSON-lines) for non-GTK frontends such as Quickshell/QML.",
    )
    parser.add_argument(
        "--socket",
        default=default_socket_path(),
        help="unix socket path (default: $XDG_RUNTIME_DIR/gk65.sock)",
    )
    parser.add_argument(
        "--backend",
        choices=["mock", "hardware"],
        default=None,
        help="device backend (default: $GK65_BACKEND or hardware)",
    )
    args = parser.parse_args(argv)
    return run_daemon(args.socket, backend_name=args.backend)


if __name__ == "__main__":
    sys.exit(main())
