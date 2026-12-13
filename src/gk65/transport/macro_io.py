"""Macro upload wire operations."""

from __future__ import annotations

from typing import Any

from ..macro_protocol import encode_macro
from . import reports
from .constants import MACRO_ALLOCATE_CMD, MACRO_CLEAR_CMD, MACRO_SAVE_CMD, MACRO_UPLOAD_CMD, REPORT_ID_MACRO


def read_macros(fd) -> list[dict[str, Any]]:
    """Read macros from the device.

    Not supported: the OEM application has no macro read-back path and no
    read command is confirmed for this firmware. Returning an empty list
    would falsely look like "no macros", so this raises instead.
    """
    raise RuntimeError(
        "Reading macros from the GK65 is not supported: no read-back command "
        "is confirmed for this firmware. Macros are kept in local layouts."
    )


def allocate_macro(fd, macro_id: int = 0, size: int = 0) -> int:
    """Allocate macro storage: ``A7 <id> <len_hi> <len_lo>``.

    Packet layout confirmed from OemDrv.exe fcn.004381c0 (``len = size + 5``).
    The device must acknowledge the request; silence is treated as failure.
    The response status semantics are not fully confirmed.

    SAFETY: requires ``GK65_ALLOW_HARDWARE_WRITE=1``.
    """
    if not reports._hardware_write_enabled():
        raise RuntimeError(
            "Hardware operations require GK65_ALLOW_HARDWARE_WRITE=1 environment variable."
        )
    length = (int(size) + 5) & 0xFFFF
    payload = bytes([
        MACRO_ALLOCATE_CMD,
        macro_id & 0xFF,
        (length >> 8) & 0xFF,
        length & 0xFF,
    ])
    reports.write_raw(fd, REPORT_ID_MACRO, payload)
    if reports.read_reports_blocking(fd, timeout_ms=500) is None:
        raise RuntimeError("GK65 did not acknowledge macro allocation")
    return macro_id & 0xFF


def save_macro(fd, macro_id: int) -> bool:
    """Send ``AA 00``, the macro-storage reset used before uploads.

    ``OemDrv.exe`` fcn.00438260 sends ``AA 00``; its only caller is the macro
    branch of ``ApplySetting`` and a failure is logged as
    ``FreeMacroID(0) failed``, so it is treated as a storage reset rather than
    a commit.  The packet does not carry the macro id; the parameter is kept
    for API compatibility.  Returns True only when the device acknowledges
    the request.

    SAFETY: requires ``GK65_ALLOW_HARDWARE_WRITE=1``.
    """
    if not reports._hardware_write_enabled():
        raise RuntimeError(
            "Hardware operations require GK65_ALLOW_HARDWARE_WRITE=1 environment variable."
        )
    reports.write_raw(fd, REPORT_ID_MACRO, bytes([MACRO_SAVE_CMD, 0x00]))
    return reports.read_reports_blocking(fd, timeout_ms=500) is not None


def clear_macro(fd, macro_id: int) -> bool:
    """Clear a macro slot.

    Not supported: command ``0xAB`` is unverified for this firmware and does
    not appear in the analysed OEM code paths. Refusing is safer than sending
    an unknown command to the keyboard.
    """
    raise RuntimeError(
        "Clearing macros on the GK65 is not supported: no verified clear "
        "command exists for this firmware."
    )


def upload_macro(fd, macro_id: int, data: bytes) -> None:
    """Upload raw macro bytes in chunks of at most 57 bytes.

    Packet layout confirmed from OemDrv.exe fcn.00438030::

        A8 <id> 00 <chunk 1..N> <total chunks> <chunk length> <data...>

    The encoding of ``data`` (macro steps) is not understood yet; callers must
    supply already-encoded bytes. Each chunk must be acknowledged.

    SAFETY: requires ``GK65_ALLOW_HARDWARE_WRITE=1``.
    """
    if not reports._hardware_write_enabled():
        raise RuntimeError(
            "Hardware operations require GK65_ALLOW_HARDWARE_WRITE=1 environment variable."
        )
    data = bytes(data)
    total = max(1, (len(data) + 56) // 57)
    for n in range(total):
        chunk = data[n * 57:(n + 1) * 57]
        packet = bytes([
            MACRO_UPLOAD_CMD, macro_id & 0xFF, 0x00, n + 1, total, len(chunk),
        ]) + chunk
        reports.write_raw(fd, REPORT_ID_MACRO, packet)
        if reports.read_reports_blocking(fd, timeout_ms=500) is None:
            raise RuntimeError(f"GK65 did not acknowledge macro chunk {n + 1}/{total}")


def write_macros(fd, macros: list[dict[str, Any]]) -> None:
    """Upload the whole macro library using the OEM sequence.

    Decompiled from ``CDevKB::ApplySetting`` (``0x438920``) and ``SetMacro``
    (``0x438030``):

    1. ``AA 00`` is sent once before any macro data.  The OEM logs
       ``FreeMacroID(0) failed`` when it is not acknowledged, so it appears to
       reset the macro storage rather than commit it.  Its exact effect is
       unconfirmed.
    2. Macro ids start at 1 and are allocated with ``A7`` (length = payload + 5).
    3. Each payload is uploaded with ``A8`` in 57-byte chunks.

    The macro payload layout is decoded in :mod:`gk65.macro_protocol`.
    Binding a macro to a key (a matrix record referencing the macro id) is not
    implemented yet.

    SAFETY: requires ``GK65_ALLOW_HARDWARE_WRITE=1``.
    """
    if not reports._hardware_write_enabled():
        raise RuntimeError(
            "Hardware operations require GK65_ALLOW_HARDWARE_WRITE=1 environment variable."
        )
    if not macros:
        return
    encoded = [
        (macro_id, encode_macro(macro))
        for macro_id, macro in enumerate(macros, start=1)
    ]
    reports.write_raw(fd, REPORT_ID_MACRO, bytes([MACRO_SAVE_CMD, 0x00]))
    if reports.read_reports_blocking(fd, timeout_ms=500) is None:
        raise RuntimeError("GK65 did not acknowledge the macro storage reset")
    for macro_id, data in encoded:
        allocate_macro(fd, macro_id, len(data))
        upload_macro(fd, macro_id, data)
