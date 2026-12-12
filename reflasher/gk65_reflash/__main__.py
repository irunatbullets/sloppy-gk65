"""Command-line entry point for the GK65 reflasher."""
from __future__ import annotations

import argparse
import json
import sys

from .bootloader import BootloaderError, build_to_bootloader_report, send_to_bootloader
from .device import (
    APP_PID,
    APP_VID,
    BOOT_PID,
    BOOT_VID,
    UPDATE_APP_PID,
    UPDATE_APP_VID,
    enumerate_interfaces,
    find_boot_device,
    find_vendor_config,
    interface_from_path,
)
from .image import ImageError, load_image


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="gk65_reflash",
        description="Recovery/reflash tool for the Geeky GK65 keyboard.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="list GK65 and OEM updater HID interfaces")

    image = sub.add_parser("image-info", help="identify a firmware image")
    image.add_argument("--image", required=True, help="path to the firmware image")

    boot = sub.add_parser(
        "enter-bootloader",
        help="send the OEM ToBootloader command (requires --allow-bootloader)",
    )
    boot.add_argument(
        "--allow-bootloader",
        action="store_true",
        help="actually send the command; without it this is a dry run",
    )
    boot.add_argument(
        "--device",
        help="explicit hidraw path (default: auto-detect the GK65 vendor interface)",
    )
    return parser.parse_args(argv)


def _cmd_list() -> int:
    interfaces = enumerate_interfaces()
    if not interfaces:
        print("No HID interfaces found.")
        return 1
    for interface in interfaces:
        print(json.dumps(interface.to_dict(), sort_keys=True))
    boot = find_boot_device()
    print(f"boot device present: {'yes: ' + boot.path if boot else 'no'}")
    return 0


def _cmd_image_info(image_path: str) -> int:
    image = load_image(image_path)
    print(json.dumps(image.to_dict(), indent=2))
    # Unrecognised images are a failure, not a success: scripts must not
    # mistake exit 0 for "verified GK65 image".
    return 0 if image.is_known else 1


def _cmd_enter_bootloader(allow: bool, device_path: str | None = None) -> int:
    if device_path is not None:
        interface = interface_from_path(device_path)
        if interface is None:
            print(f"no HID interface found at {device_path}")
            return 1
    else:
        interface = find_vendor_config()
    if interface is None:
        print(
            "GK65 vendor interface not found "
            f"(expected {APP_VID:04x}:{APP_PID:04x})."
        )
        return 1
    if not allow:
        report = build_to_bootloader_report()
        print(
            f"dry run: would send {report[:4].hex(' ')}... to {interface.path}\n"
            "pass --allow-bootloader to actually send it (this reboots the keyboard)"
        )
        return 0
    try:
        send_to_bootloader(interface, allow=True)
    except BootloaderError as exc:
        print(f"failed: {exc}")
        return 1
    print(
        "ToBootloader sent. Re-check USB enumeration for "
        f"{BOOT_VID:04x}:{BOOT_PID:04x} or {UPDATE_APP_VID:04x}:{UPDATE_APP_PID:04x}."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(list(sys.argv[1:] if argv is None else argv))
    if args.command == "list":
        return _cmd_list()
    if args.command == "image-info":
        try:
            return _cmd_image_info(args.image)
        except ImageError as exc:
            print(f"error: {exc}")
            return 1
    if args.command == "enter-bootloader":
        return _cmd_enter_bootloader(args.allow_bootloader, args.device)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
