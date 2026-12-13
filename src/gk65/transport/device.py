"""GK65 device discovery and the stateful HID transport handle."""

from __future__ import annotations

import fcntl
import glob
import os
from pathlib import Path
from typing import Any

from . import reports
from .constants import HIDIOCGRAWINFO, PID, VID


def get_device_info(fd):
    buf = bytearray(8)
    fcntl.ioctl(fd, HIDIOCGRAWINFO, buf, True)
    return {
        "bustype": int.from_bytes(buf[0:4], "little"),
        "vendor": int.from_bytes(buf[4:6], "little"),
        "product": int.from_bytes(buf[6:8], "little"),
    }


class HidTransport:
    """Stateful HID transport for the GK65 vendor config interface.

    The transport owns the open file descriptor. Callers use connect()/close()
    and the read/write helpers. No device is opened at construction time.
    """

    def __init__(self, device_path: str | None = None, *, vendor_id: int = VID, product_id: int = PID):
        self.device_path = device_path
        self.vendor_id = vendor_id
        self.product_id = product_id
        self.fd: int | None = None
        self.selected_path: str | None = None

    @property
    def is_connected(self) -> bool:
        return self.fd is not None

    def connect(self) -> int:
        if self.fd is not None:
            return self.fd
        if self.device_path:
            fd = open_device_path(self.device_path, vendor_id=self.vendor_id, product_id=self.product_id)
            self.fd = fd
            self.selected_path = self.device_path
            return fd
        candidates = enumerate_devices(vendor_id=self.vendor_id, product_id=self.product_id)
        if not candidates:
            raise RuntimeError(
                f"GK65 device not found (VID {self.vendor_id:04X} PID {self.product_id:04X}). "
                "Check that the keyboard is connected and visible in /sys/class/hidraw."
            )
        ordered = sorted(
            candidates,
            key=lambda candidate: (not candidate["is_vendor_config_interface"], not candidate["has_report_id_04"], candidate["path"]),
        )
        errors = []
        for candidate_device in ordered:
            path = candidate_device["path"]
            try:
                fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
            except OSError as exc:
                hint = ""
                try:
                    file_stat = os.stat(path)
                    hint = f" (mode={oct(file_stat.st_mode & 0o777)}, uid={file_stat.st_uid}, gid={file_stat.st_gid})"
                except OSError:
                    pass
                errors.append(f"{path}: open failed: {exc}{hint}")
                continue
            try:
                info = get_device_info(fd)
            except OSError as exc:
                errors.append(f"{path}: ioctl HIDIOCGRAWINFO failed: {exc}")
                os.close(fd)
                continue
            if info["vendor"] != self.vendor_id or info["product"] != self.product_id:
                errors.append(f"{path}: ioctl VID/PID mismatch ({info['vendor']:04X}:{info['product']:04X})")
                os.close(fd)
                continue
            if not candidate_device["has_report_id_04"]:
                errors.append(f"{path}: no report ID 0x04 in descriptor")
                os.close(fd)
                continue
            self.fd = fd
            self.selected_path = path
            return fd
        detail = "; ".join(errors) if errors else "no usable interface"
        seen = ", ".join(f"{device['path']}({'config' if device['is_vendor_config_interface'] else 'kbd'})" for device in ordered) or "none"
        raise RuntimeError(
            f"GK65 vendor config interface not found/openable (VID {self.vendor_id:04X} PID {self.product_id:04X}). "
            f"Candidates: {seen}. Errors: {detail}"
        )

    def close(self) -> None:
        if self.fd is not None:
            try:
                os.close(self.fd)
            finally:
                self.fd = None

    def read_reports(self, timeout_ms: int = 100):
        if self.fd is None:
            raise RuntimeError("transport not connected")
        return reports.read_report_blocking(self.fd, timeout_ms=timeout_ms)

    def drain(self, quiet_ms: int = 120):
        if self.fd is None:
            return []
        return reports.drain_reports(self.fd, quiet_ms=quiet_ms)

    def write(self, report_id: int, data: bytes) -> None:
        if self.fd is None:
            raise RuntimeError("transport not connected")
        reports.write_raw(self.fd, report_id, data)


def open_device_path(path: str, *, vendor_id: int = VID, product_id: int = PID) -> int:
    """Open an explicit hidraw path after validating it is the expected GK65."""
    fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    try:
        info = get_device_info(fd)
        if info["vendor"] != vendor_id or info["product"] != product_id:
            raise RuntimeError(
                f"{path} is not GK65 {vendor_id:04X}:{product_id:04X} (got {info['vendor']:04X}:{info['product']:04X})"
            )
        return fd
    except Exception:
        os.close(fd)
        raise


def _parse_uevent(path: Path) -> dict[str, str]:
    info: dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                info[k.strip()] = v.strip()
    except OSError:
        pass
    return info


def _hid_id_from_uevent(uevent: dict[str, str]) -> tuple[int, int] | None:
    # HID_ID format: 0003:00003532:0000C0C2 (bus:vid:pid)
    hid_id = uevent.get("HID_ID")
    if not hid_id:
        return None
    parts = hid_id.split(":")
    if len(parts) != 3:
        return None
    try:
        return int(parts[1], 16), int(parts[2], 16)
    except ValueError:
        return None


def enumerate_devices(*, vendor_id: int = VID, product_id: int = PID) -> list[dict[str, Any]]:
    """Enumerate matching GK65 HID interfaces.

    Returns dicts with path, vendor/product, report descriptor evidence, and
    whether the interface looks like the vendor config interface (report ID 0x04
    + vendor usage page 0xFF00 + 63-byte reports).
    """
    devices: list[dict[str, Any]] = []
    for hidraw in sorted(glob.glob("/dev/hidraw*")):
        name = os.path.basename(hidraw)
        sysfs_device_path = Path(f"/sys/class/hidraw/{name}/device")
        uevent = _parse_uevent(sysfs_device_path / "uevent")
        ids = _hid_id_from_uevent(uevent)
        if ids is None:
            continue
        vid, pid = ids
        if vid != vendor_id or pid != product_id:
            continue
        report_descriptor_path = sysfs_device_path / "report_descriptor"
        try:
            report_descriptor = report_descriptor_path.read_bytes()
        except OSError:
            report_descriptor = b""
        has_report_04 = b"\x85\x04" in report_descriptor
        has_vendor_page = b"\x06\x00\xff" in report_descriptor or b"\x06\x00\xFF" in report_descriptor
        # 0x95 0x3f = 63 report count (common for this device)
        has_63 = b"\x95\x3f" in report_descriptor.lower() or b"\x95\x3f" in report_descriptor
        devices.append({
            "path": hidraw,
            "name": name,
            "vendor_id": vid,
            "product_id": pid,
            "hid_name": uevent.get("HID_NAME", ""),
            "hid_phys": uevent.get("HID_PHYS", ""),
            "hid_uniq": uevent.get("HID_UNIQ", ""),
            "report_descriptor_len": len(report_descriptor),
            "has_report_id_04": has_report_04,
            "has_vendor_page": has_vendor_page,
            "has_63_byte_reports": has_63,
            "is_vendor_config_interface": has_report_04 and has_vendor_page,
        })
    return devices


def gk65_config_permission_problem() -> str | None:
    """Return the config node's path if present but not openable, else None.

    Used for first-run guidance: the GK65 is plugged in (found via sysfs,
    so this works whatever hidraw number it currently has) but Linux
    permissions block opening it - typically the one-time udev rule
    from the README has not been installed on this machine yet.
    """
    for device in enumerate_devices():
        if device["is_vendor_config_interface"]:
            if not os.access(device["path"], os.R_OK | os.W_OK):
                return device["path"]
            return None
    return None


UDEV_RULE_FILENAME = "70-gk65-hid.rules"
UDEV_RULE_CONTENT = (
    'KERNEL=="hidraw*", SUBSYSTEM=="hidraw", '
    'ATTRS{idVendor}=="3532", ATTRS{idProduct}=="c0c2", '
    'MODE="0666", TAG+="uaccess"\n'
)
UDEV_SETUP_COMMAND = (
    "sudo tee /etc/udev/rules.d/70-gk65-hid.rules <<'EOF'\n"
    + UDEV_RULE_CONTENT
    + "EOF\n"
    "sudo udevadm control --reload-rules && "
    "sudo udevadm trigger --subsystem-match=hidraw"
)


def open_gk65_config_interface(*, vendor_id: int = VID, product_id: int = PID) -> int:
    """Open the GK65 vendor config HID interface and return an fd.

    Selection is by VID/PID + report descriptor evidence (report ID 0x04 on a
    vendor usage page). The actual /dev/hidraw node name is not hardcoded.
    """
    candidates = enumerate_devices(vendor_id=vendor_id, product_id=product_id)
    if not candidates:
        raise RuntimeError(
            f"GK65 device not found (VID {vendor_id:04X} PID {product_id:04X}). "
            "Check that the keyboard is connected and visible in /sys/class/hidraw."
        )

    # Prefer the vendor config interface.
    ordered = sorted(
        candidates,
        key=lambda candidate: (
            not candidate["is_vendor_config_interface"],
            not candidate["has_report_id_04"],
            candidate["path"],
        ),
    )

    errors: list[str] = []
    for candidate_device in ordered:
        path = candidate_device["path"]
        try:
            fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        except OSError as exc:
            # Add actionable diagnostics.
            hint = ""
            try:
                file_stat = os.stat(path)
                hint = f" (mode={oct(file_stat.st_mode & 0o777)}, uid={file_stat.st_uid}, gid={file_stat.st_gid})"
            except OSError:
                pass
            errors.append(f"{path}: open failed: {exc}{hint}")
            continue
        try:
            info = get_device_info(fd)
        except OSError as exc:
            errors.append(f"{path}: ioctl HIDIOCGRAWINFO failed: {exc}")
            os.close(fd)
            continue
        if info["vendor"] != vendor_id or info["product"] != product_id:
            errors.append(
                f"{path}: ioctl VID/PID mismatch ({info['vendor']:04X}:{info['product']:04X})"
            )
            os.close(fd)
            continue
        # Require report ID 0x04 for config transport.
        if not candidate_device["has_report_id_04"]:
            errors.append(f"{path}: no report ID 0x04 in descriptor")
            os.close(fd)
            continue
        # Success.
        return fd

    detail = "; ".join(errors) if errors else "no usable interface"
    seen = ", ".join(
        f"{candidate['path']}({'config' if candidate['is_vendor_config_interface'] else 'kbd'})" for candidate in ordered
    ) or "none"
    raise RuntimeError(
        f"GK65 vendor config interface not found/openable (VID {vendor_id:04X} PID {product_id:04X}). "
        f"Candidates: {seen}. Errors: {detail}"
    )


# Backwards-compatible alias: the old name suggested it merely
# located the device; it opens the config interface and returns its fd.
find_device = open_gk65_config_interface
