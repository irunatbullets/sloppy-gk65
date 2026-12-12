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
        "--send-default-layout",
        action="store_true",
        help=(
            "send the built-in factory layout to the GK65 and exit "
            "(requires GK65_ALLOW_HARDWARE_WRITE=1; the device acknowledges "
            "each chunk but cannot be read back)"
        ),
    )
    parser.add_argument(
        "--allow-write",
        action="store_true",
        help="allow writes to the real keyboard (same as GK65_ALLOW_HARDWARE_WRITE=1)",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="enable debug logging (same as GK65_DEBUG=1)",
    )
    parser.add_argument(
        "--factory-reset",
        action="store_true",
        help=(
            "write the factory base matrix and an empty sparse Fn matrix "
            "to the GK65 and exit (requires GK65_ALLOW_HARDWARE_WRITE=1)"
        ),
    )
    parser.add_argument(
        "--no-commit",
        action="store_true",
        help=(
            "deprecated no-op, kept for compatibility: the OEM Apply sends "
            "no ResetMatrix, and neither does this app any more"
        ),
    )
    parser.add_argument(
        "--layer",
        choices=["base", "fn", "both"],
        default="base",
        help="layer(s) for --send-default-layout (default: base)",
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


def _configure_logging() -> None:
    """Log to stderr when a terminal is attached and always to a log file.

    AppImages normally have no terminal, so the Settings debug switch writes
    to ``$XDG_STATE_HOME/gk65/gk65.log`` (``~/.local/state/gk65/gk65.log``).
    """
    import logging
    from logging.handlers import RotatingFileHandler

    from .storage import default_log_path

    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    handlers: list[logging.Handler] = []
    if sys.stderr.isatty():
        stream = logging.StreamHandler()
        stream.setFormatter(formatter)
        handlers.append(stream)
    log_path = default_log_path()
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_path, maxBytes=1_000_000, backupCount=2, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        handlers.append(file_handler)
    except OSError:
        pass
    logging.basicConfig(
        level=logging.DEBUG if os.environ.get("GK65_DEBUG") else logging.INFO,
        handlers=handlers or [logging.NullHandler()],
    )


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    args, unknown = _parse_args(raw)

    if args.factory_reset:
        args.send_default_layout = True
        args.layer = "both"

    if args.allow_write:
        os.environ["GK65_ALLOW_HARDWARE_WRITE"] = "1"
    if args.debug:
        os.environ["GK65_DEBUG"] = "1"

    _configure_logging()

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

    if args.send_default_layout:
        from .backend import HardwareKeyboardBackend
        from .model.keymap import Keymap
        from .model.layout import gk65_layout

        device_path = args.device or os.environ.get("GK65_DEVICE_PATH")
        backend = HardwareKeyboardBackend(device_path=device_path)
        try:
            info = backend.connect()
            print(
                f"Connected to {info.name} "
                f"({info.vendor_id:04x}:{info.product_id:04x}) "
                f"at {backend._transport.selected_path}"
            )
            layout = gk65_layout()
            keymap = Keymap(layout)
            layers = ["base", "fn"] if args.layer == "both" else [args.layer]
            for layer in layers:
                if layer == "base":
                    values = keymap.assignments(layer)
                    backend.write_keymap(values, layer)
                else:
                    # Sparse Fn: the factory layout has no Fn overrides, so
                    # this sends placeholder slots only (firmware defaults).
                    backend.write_keymap(
                        keymap.override_assignments(layer),
                        layer,
                        physical_indices=[key.matrix_index for key in layout],
                    )
                acks = backend.last_write_acks.get(layer, ())
                print(f"{layer}: {len(acks)} chunk acknowledgement(s)")
                for number, ack in enumerate(acks, start=1):
                    print(f"  {number:02d}: {ack.hex(' ')}")
            print("ResetMatrix not sent (OEM Apply does not send it)")
            print(
                "Done. The GK65 has no configuration read-back; "
                "verify the keys manually."
            )
            return 0
        except Exception as exc:
            print(f"Send failed: {exc}")
            return 1
        finally:
            try:
                backend.disconnect()
            except Exception:
                pass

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
