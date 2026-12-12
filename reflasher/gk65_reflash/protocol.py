"""HID report framing used by the OEM updater.

The updater talks to HID interfaces with the Windows ``ReadFile``/``WriteFile``
convention: the buffer always starts with the report-ID byte, followed by the
report itself. The DLL's helpers (VA ``0x10002d40`` write, ``0x10002e50`` read)
transfer 65 bytes total and strip/insert the first byte accordingly.

Two interfaces are involved:

* application vendor collection - report ID ``0x04``, 63-byte payload;
* bootloader - report ID ``0x00`` (the helper's default), 64-byte payload.
"""
from __future__ import annotations

REPORT_ID_APP = 0x04
REPORT_ID_BOOT = 0x00
PAYLOAD_APP = 63
PAYLOAD_BOOT = 64
FRAME_SIZE = 1 + 64


class ProtocolError(ValueError):
    """Raised for malformed HID frames."""


def payload_size(report_id: int) -> int:
    if report_id == REPORT_ID_APP:
        return PAYLOAD_APP
    if report_id == REPORT_ID_BOOT:
        return PAYLOAD_BOOT
    raise ProtocolError(f"unknown report ID: {report_id:#04x}")


def frame_report(report_id: int, payload: bytes) -> bytes:
    """Build the ``report-ID + report`` buffer expected by ``WriteFile``."""
    size = payload_size(report_id)
    if len(payload) > size:
        raise ProtocolError(
            f"payload too large for report ID {report_id:#04x}: "
            f"{len(payload)} > {size}"
        )
    return bytes([report_id]) + bytes(payload).ljust(size, b"\x00")


def unframe_report(data: bytes) -> tuple[int, bytes]:
    """Split a ``ReadFile`` buffer into ``(report_id, report)``."""
    if len(data) < 2:
        raise ProtocolError(f"short HID frame: {len(data)} byte(s)")
    return data[0], bytes(data[1:])
