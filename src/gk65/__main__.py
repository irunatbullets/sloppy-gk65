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
        help="use a specific JSON profile/layout store instead of the default location",
    )
    parser.add_argument(
        "--backend",
        choices=["mock", "hardware"],
        default=None,
        help="device backend: mock (default) or hardware (real GK65 HID device)",
    )
    parser.add_argument(
        "--device",
        metavar="HIDRAW",
        help="explicit hidraw device path for hardware backend (e.g. /dev/hidraw4)",
    )
    parser.add_argument(
        "--list-devices",
        action="store_true",
        help="list detected GK65 HID interfaces and exit",
    )
    parser.add_argument(
        "--probe",
        action="store_true",
        help="connect to the selected GK65 and perform a safe read-only HID probe (no config writes)",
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

    if args.list_devices:
        from .transport import enumerate_devices
        devs = enumerate_devices()
        if not devs:
            print("No GK65 HID interfaces found (VID 3532 PID C0C2).")
            return 1
        for d in devs:
            role = "config" if d["is_vendor_config_interface"] else "other"
            print(
                f"{d['path']} role={role} vid={d['vendor_id']:04x} pid={d['product_id']:04x} "
                f"report04={d['has_report_id_04']} vendor_page={d['has_vendor_page']} "
                f"name={d['hid_name']!r} phys={d['hid_phys']!r}"
            )
        return 0

    if args.probe:
        from .backend import HardwareKeyboardBackend
        import json
        device_path = args.device or os.environ.get("GK65_DEVICE_PATH")
        backend = HardwareKeyboardBackend(device_path=device_path)
        try:
            info = backend.connect()
            result = {
                "connected": True,
                "device": {
                    "name": info.name,
                    "vendor_id": f"{info.vendor_id:04x}",
                    "product_id": f"{info.product_id:04x}",
                    "path": backend._transport.selected_path,
                },
                "probe": backend.probe(),
            }
            print(json.dumps(result, indent=2))
            return 0
        except Exception as exc:
            print(f"Probe failed: {exc}")
            return 1
        finally:
            try:
                backend.disconnect()
            except Exception:
                pass

    if args.profile:
        os.environ["GK65_PROFILE_PATH"] = args.profile
        os.environ.setdefault("GK65_LAYOUTS_PATH", args.profile)
    if args.backend:
        os.environ["GK65_BACKEND"] = args.backend
    if args.device:
        os.environ["GK65_DEVICE_PATH"] = args.device

    # Imported lazily so --version and --help work without GTK installed.
    from gi.repository import GLib

    from .ui.application import Gk65Application

    application = Gk65Application()
    if args.smoke_test:
        GLib.timeout_add(1_800, application.quit)

    return application.run([sys.argv[0], *unknown])


if __name__ == "__main__":
    raise SystemExit(main())
