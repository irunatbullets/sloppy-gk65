"""Command-line entry point for the GK65 application."""

from __future__ import annotations

import argparse
import os
import sys

from .appinfo import __version__


def _parse_args(argv: list[str]) -> tuple[argparse.Namespace, list[str]]:
    parser = argparse.ArgumentParser(
        prog="gk65",
        description="Native key remapping and macro editor for the GK65 keyboard.",
    )
    parser.add_argument(
        "--profile",
        metavar="PATH",
        help="use a specific JSON profile instead of the default location",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="start the window and quit automatically (for CI/display checks)",
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="print the application version and exit",
    )
    return parser.parse_known_args(argv)


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    args, unknown = _parse_args(raw)

    if args.version:
        print(f"gk65 {__version__}")
        return 0

    if args.profile:
        os.environ["GK65_PROFILE_PATH"] = args.profile

    # Imported lazily so --version and --help work without GTK installed.
    from gi.repository import GLib

    from .ui.application import Gk65Application

    application = Gk65Application()
    if args.smoke_test:
        GLib.timeout_add(1_800, application.quit)

    return application.run([sys.argv[0], *unknown])


if __name__ == "__main__":
    raise SystemExit(main())
