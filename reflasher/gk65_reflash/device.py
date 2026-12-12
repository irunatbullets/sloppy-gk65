"""USB/HID discovery for the GK65 and its OEM updater identities.

The OEM updater (``UsbHid_v1.2.6.dll``) enumerates HID interfaces through
SetupAPI and opens them with ``CreateFileA``. On Linux the same interfaces are
``/dev/hidraw*`` nodes, described by sysfs. This module maps those nodes back to
the identities the updater knows about.
"""
from __future__ import annotations

import glob
from dataclasses import dataclass
from pathlib import Path

#: Normal GK65 application.
APP_VID = 0x3532
APP_PID = 0xC0C2

#: Boot device expected by the OEM updater (``[BOOTDEVICE_INFO]``).
BOOT_VID = 0x352D
BOOT_PID = 0x1101

#: App device expected by the OEM updater (``[APPDEVICE_INFO]``).
UPDATE_APP_VID = 0x1928
UPDATE_APP_PID = 0x0078

KNOWN_IDENTITIES: dict[tuple[int, int], str] = {
    (APP_VID, APP_PID): "GK65 application",
    (BOOT_VID, BOOT_PID): "OEM updater boot device",
    (UPDATE_APP_VID, UPDATE_APP_PID): "OEM updater app device",
}


@dataclass(frozen=True, slots=True)
class HidInterface:
    """One HID interface exposed by a USB device."""

    path: str
    vid: int
    pid: int
    name: str
    phys: str
    has_report_id_4: bool
    has_vendor_page: bool

    @property
    def identity(self) -> str:
        return KNOWN_IDENTITIES.get(
            (self.vid, self.pid), f"unknown {self.vid:04x}:{self.pid:04x}"
        )

    @property
    def is_vendor_config(self) -> bool:
        """True for the writable vendor collection (report ID 4, page 0xFF00)."""
        return self.has_report_id_4 and self.has_vendor_page

    def to_dict(self) -> dict[str, object]:
        return {
            "path": self.path,
            "vid": f"{self.vid:04x}",
            "pid": f"{self.pid:04x}",
            "identity": self.identity,
            "name": self.name,
            "phys": self.phys,
            "vendor_config": self.is_vendor_config,
        }


def parse_uevent(text: str) -> dict[str, str]:
    """Parse a sysfs ``uevent`` file into a mapping (testable, no I/O)."""
    values: dict[str, str] = {}
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep:
            values[key.strip()] = value.strip()
    return values


def ids_from_hid_id(hid_id: str) -> tuple[int, int] | None:
    """Decode ``HID_ID=0003:00003532:0000C0C2`` into ``(vid, pid)``."""
    parts = hid_id.split(":")
    if len(parts) != 3:
        return None
    try:
        return int(parts[1], 16), int(parts[2], 16)
    except ValueError:
        return None


def classify_descriptor(descriptor: bytes) -> tuple[bool, bool]:
    """Return ``(has_report_id_4, has_vendor_page)`` for a HID report descriptor."""
    return b"\x85\x04" in descriptor, b"\x06\x00\xff" in descriptor


def interface_from_path(hidraw: str) -> HidInterface | None:
    """Build the interface record for one explicit hidraw path, or None."""
    sysfs = Path(f"/sys/class/hidraw/{Path(hidraw).name}/device")
    try:
        uevent = parse_uevent((sysfs / "uevent").read_text())
    except OSError:
        return None
    ids = ids_from_hid_id(uevent.get("HID_ID", ""))
    if ids is None:
        return None
    vid, pid = ids
    try:
        descriptor = (sysfs / "report_descriptor").read_bytes()
    except OSError:
        descriptor = b""
    has_report_id_4, has_vendor_page = classify_descriptor(descriptor)
    return HidInterface(
        path=hidraw,
        vid=vid,
        pid=pid,
        name=uevent.get("HID_NAME", ""),
        phys=uevent.get("HID_PHYS", ""),
        has_report_id_4=has_report_id_4,
        has_vendor_page=has_vendor_page,
    )


def enumerate_interfaces(
    *, vendor_id: int | None = None, product_id: int | None = None
) -> list[HidInterface]:
    """List HID interfaces from sysfs, optionally filtered by USB identity."""
    interfaces: list[HidInterface] = []
    for hidraw in sorted(glob.glob("/dev/hidraw*")):
        interface = interface_from_path(hidraw)
        if interface is None:
            continue
        if vendor_id is not None and interface.vid != vendor_id:
            continue
        if product_id is not None and interface.pid != product_id:
            continue
        interfaces.append(interface)
    return interfaces


def find_vendor_config() -> HidInterface | None:
    """Return the GK65 vendor config interface, if present."""
    for interface in enumerate_interfaces(vendor_id=APP_VID, product_id=APP_PID):
        if interface.is_vendor_config:
            return interface
    return None


def find_boot_device() -> HidInterface | None:
    """Return an interface with an OEM updater boot/app identity, if present."""
    for interface in enumerate_interfaces():
        if (interface.vid, interface.pid) in (
            (BOOT_VID, BOOT_PID),
            (UPDATE_APP_VID, UPDATE_APP_PID),
        ):
            return interface
    return None
