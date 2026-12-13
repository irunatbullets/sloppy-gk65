"""Raw HID report IO and the explicit hardware-write safety gate."""

from __future__ import annotations

import os
import select

from .constants import REPORT_SIZE


def read_report_blocking(fd, timeout_ms: int = 100) -> bytes | None:
    """Read a single HID input report, waiting up to timeout_ms."""
    readable, _, _ = select.select([fd], [], [], timeout_ms / 1000.0)
    if not readable:
        return None
    try:
        report = os.read(fd, REPORT_SIZE)
        return report or None
    except BlockingIOError:
        return None
    except OSError:
        return None


def drain_reports(fd, quiet_ms: int = 120) -> list[bytes]:
    """Read until no report arrives for quiet_ms."""
    reports: list[bytes] = []
    while True:
        report = read_report_blocking(fd, timeout_ms=quiet_ms)
        if report is None:
            break
        reports.append(report)
    return reports


def write_raw(fd, report_id: int, data: bytes) -> None:
    """Write a raw HID report to the device."""
    if len(data) > REPORT_SIZE - 1:
        raise ValueError(f"Report data too large: {len(data)} bytes")
    payload = bytes(data).ljust(REPORT_SIZE - 1, b"\x00")
    report = bytes([report_id]) + payload
    os.write(fd, report)



def hardware_writes_enabled() -> bool:
    # Safety guard: real hardware writes are only allowed when explicitly enabled.
    # This prevents accidental/speculative writes while protocol is still being confirmed.
    return os.environ.get("GK65_ALLOW_HARDWARE_WRITE", "").strip() == "1"



def _read_echo_ack(fd, expected: bytes, timeout_ms: int = 500) -> bytes | None:
    """Wait for the device's echo of the packet just sent.

    The GK65 echoes every vendor-interface write back verbatim (seen in
    the 2026-12-11 USBPcap capture), so acceptance means an exact echo.
    Unrelated reports arriving meanwhile are ignored until the deadline,
    instead of counting as this chunk's acknowledgement.
    """
    import time

    deadline = time.monotonic() + timeout_ms / 1000.0
    while True:
        remaining_ms = int((deadline - time.monotonic()) * 1000)
        if remaining_ms <= 0:
            return None
        report = read_report_blocking(fd, timeout_ms=remaining_ms)
        if report is None:
            return None
        if report == expected:
            return report


# Backwards-compatible aliases (plural name suggested a multi-report
# read; the function reads exactly one report).
read_reports_blocking = read_report_blocking
_hardware_write_enabled = hardware_writes_enabled
