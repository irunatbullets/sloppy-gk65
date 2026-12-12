"""Bootloader entry for the GK65.

The OEM application sends a vendor HID report to ask the keyboard to reboot
into its bootloader (``chipGoToBootFirmware``). The project's protocol notes
identify the payload as ``A5 01`` on report ID ``0x04`` (the command whose
error strings are ``CDevKB::ToBootloader``).

This is a one-way step until a working flash path exists, so it is gated twice:
``allow=True`` must be passed explicitly and the target must be the known GK65
vendor interface.
"""
from __future__ import annotations

import fcntl
import os

from .device import APP_PID, APP_VID, HidInterface

REPORT_ID_CONFIG = 0x04
REPORT_SIZE = 64
TO_BOOTLOADER = bytes([0xA5, 0x01])
HIDIOCGRAWINFO = 0x80084803


class BootloaderError(RuntimeError):
    """Raised when bootloader entry is refused or fails."""


def build_to_bootloader_report() -> bytes:
    """Build the 64-byte ToBootloader report (report ID + padded payload)."""
    return bytes([REPORT_ID_CONFIG]) + TO_BOOTLOADER.ljust(REPORT_SIZE - 1, b"\x00")


def send_to_bootloader(interface: HidInterface, *, allow: bool = False) -> bool:
    """Send ToBootloader to the GK65 vendor interface.

    Refuses unless ``allow`` is true and the interface is the GK65 vendor
    collection. Returns True when the report was written; the reboot itself
    is asynchronous and must be confirmed by re-enumerating USB.
    """
    if not allow:
        raise BootloaderError(
            "refusing to send ToBootloader: pass allow=True only after a flash "
            "path is verified"
        )
    if (interface.vid, interface.pid) != (APP_VID, APP_PID):
        raise BootloaderError(
            f"not a GK65 application interface: {interface.vid:04x}:{interface.pid:04x}"
        )
    if not interface.is_vendor_config:
        raise BootloaderError(f"{interface.path} is not the vendor config collection")
    try:
        fd = os.open(interface.path, os.O_RDWR | os.O_NONBLOCK)
    except OSError as exc:
        raise BootloaderError(f"cannot open {interface.path}: {exc}") from exc
    try:
        _verify_fd(fd, interface.path)
        report = build_to_bootloader_report()
        try:
            written = os.write(fd, report)
        except OSError as exc:
            raise BootloaderError(
                f"failed to write ToBootloader report to {interface.path}: {exc}"
            ) from exc
        if written != len(report):
            raise BootloaderError(
                f"short write to {interface.path}: {written}/{len(report)} bytes"
            )
    finally:
        os.close(fd)
    return True


def _verify_fd(fd: int, path: str) -> None:
    """Re-check VID/PID from the opened fd itself (not caller-supplied
    dataclass fields, which an in-process caller could forge)."""
    info = bytearray(8)
    try:
        fcntl.ioctl(fd, HIDIOCGRAWINFO, info, True)
    except OSError as exc:
        raise BootloaderError(f"cannot verify {path} via HIDIOCGRAWINFO: {exc}") from exc
    vid = int.from_bytes(info[4:6], "little")
    pid = int.from_bytes(info[6:8], "little")
    if (vid, pid) != (APP_VID, APP_PID):
        raise BootloaderError(
            f"{path} is not a GK65 application interface: {vid:04x}:{pid:04x}"
        )
