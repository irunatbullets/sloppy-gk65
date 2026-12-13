"""Matrix (keymap) wire encoding: LWKB records, payloads, chunks, probe."""

from __future__ import annotations

from typing import Any, Mapping

from ..macro_protocol import VK_TO_HID
from ..model.keymap import FUNCTION_MACRO_TYPES
from . import reports
from .constants import (
    LAYER_TO_SUBCMD,
    MATRIX_CHUNK_DATA,
    MATRIX_CHUNKS,
    MATRIX_CMD,
    MATRIX_COMMIT,
    MATRIX_QUERY,
    MATRIX_READ_CMD,
    MATRIX_RECORDS,
    MATRIX_RECORD_SIZE,
    PID,
    REPORT_ID_CONFIG,
    REPORT_SIZE,
    VID,
)


def make_matrix_query(layer: str = "base") -> bytes:
    """Build the read-only matrix query confirmed in OemDrv.exe fcn.00437e70.

    The device answers with a short status/matrix report, not a keymap dump.
    """
    return MATRIX_QUERY


def make_matrix_query_generic() -> bytes:
    return bytes([MATRIX_READ_CMD, 0x02, 0x00, 0x01])


_HID_TO_VK = {usage: vk for vk, usage in VK_TO_HID.items()}


# ---------------------------------------------------------------------------
# CDevLWKB record encoding
#
# Decoded 2026-12-12 from OemDrv.exe (C0C2) ``keyinfo_to_hardware_code``
# at 0x43a6a0, the base builder at 0x43bac0 and the Fn builder at 0x43bb80,
# and confirmed byte-for-byte against the 2026-12-11 USBPcap captures of a
# real OEM Apply.  Each 6-byte record is:
#
#     <matrix index> <32-bit hardware code, little-endian> <0x00>
#
# The hardware code is *not* the CDevKB ``<usage> <type> <flags>`` triple
# this module used until 2026-12-12 (that grafted the CDevKB record layout
# onto the LWKB packet framing and was the reason custom remaps were
# acknowledged but did not reliably take effect).
# ---------------------------------------------------------------------------

#: Hardware codes (u32) for sloppy65 media functions (Cfg.ini type 0x04),
#: from the jump table at 0x43ab3c in ``keyinfo_to_hardware_code`` (OEM
#: internal types 3/4, keyed by the Cfg.ini media code).
MEDIA_HARDWARE_CODES: dict[int, int] = {
    0x21: 0xA0,
    0x22: 0x93,
    0x23: 0x94,
    0x24: 0x95,
    0x25: 0x96,
    0x26: 0x90,
    0x27: 0x91,
    0x28: 0x92,
    0x30: 0xA2,
    0x31: 0xA4,
    0x32: 0xA1,
    0x33: 0xA5,
    0x34: 0xA3,
    0x35: 0xA6,
    0x36: 0xA7,
    0x37: 0xA8,
    0x38: 0xA9,
    0x39: 0xAA,
}

#: Hardware codes (u32) for sloppy65 hardware functions (Cfg.ini type 0x08),
#: from the indexed table at 0x43aa64/0x43aa98 (OEM internal type 8, keyed
#: by the Cfg.ini hardware code).
HARDWARE_FUNCTION_CODES: dict[int, int] = {
    0x01: 0x09FB,
    0x02: 0x0EFB,
    0x04: 0x07FB,
    0x05: 0x08FB,
    0x06: 0x04FB,
    0x07: 0x05FB,
    0x08: 0x00FB,
    0x09: 0x01FB,
    0x0A: 0x02FB,
    0x0B: 0x0DFB,
    0x0C: 0x10FB,
    0xA2: 0x00BF,
}

#: Modifier VK codes encoded as a modifier bitmask in hardware-code byte 1
#: (record byte 2), matching the OEM factory matrix: LCtrl fc 01, LShift
#: fc 02, LAlt fc 04, RCtrl fc 10, RShift fc 20, RAlt fc 40.  Generic
#: modifiers map to their left-hand equivalent, as in ``VK_TO_HID``.
MODIFIER_VK_TO_MASK: dict[int, int] = {
    0xA2: 0x01,  # VK_LCONTROL
    0x11: 0x01,  # VK_CONTROL (generic -> left)
    0xA0: 0x02,  # VK_LSHIFT
    0x10: 0x02,  # VK_SHIFT (generic -> left)
    0xA4: 0x04,  # VK_LMENU
    0x12: 0x04,  # VK_MENU (generic -> left)
    0xA3: 0x10,  # VK_RCONTROL
    0xA1: 0x20,  # VK_RSHIFT
    0xA5: 0x40,  # VK_RMENU
}

VK_FN_PSEUDO = 0xFA  # pseudo-VK for the Fn key in the OEM internal model

_MASK_TO_VK = {mask: vk for vk, mask in MODIFIER_VK_TO_MASK.items()}


def _decode_lwkb_record(record_bytes: bytes) -> dict[str, int] | None:
    """Decode one LWKB record, or return None if it is not an LWKB shape."""
    if len(record_bytes) != 6:
        return None
    hardware_code_value = int.from_bytes(record_bytes[1:5], "little")
    if hardware_code_value == 0:
        return {"type": 0x02, "code": 0x00, "flags": 0} if record_bytes[0] else None
    if hardware_code_value == 0xFF:
        return {"type": 0x02, "code": VK_FN_PSEUDO, "flags": 0}
    if hardware_code_value == 0xFE:
        return {"type": 0x02, "code": 0xFB, "flags": 0}
    low_byte = hardware_code_value & 0xFF
    if low_byte == 0xFC:
        modifier_mask, hid_usage, third_byte = (
            (hardware_code_value >> 8) & 0xFF,
            (hardware_code_value >> 16) & 0xFF,
            (hardware_code_value >> 24) & 0xFF,
        )
        if modifier_mask and not hid_usage and not third_byte and modifier_mask in _MASK_TO_VK:
            return {"type": 0x02, "code": _MASK_TO_VK[modifier_mask], "flags": 0}
        code = _HID_TO_VK.get(hid_usage, hid_usage)
        return {"type": 0x02, "code": code, "flags": modifier_mask}
    for code, value in MEDIA_HARDWARE_CODES.items():
        if hardware_code_value == value:
            return {"type": 0x04, "code": code, "flags": 0}
    for code, value in HARDWARE_FUNCTION_CODES.items():
        if hardware_code_value == value:
            return {"type": 0x08, "code": code, "flags": 0}
    if low_byte in FUNCTION_MACRO_TYPES:
        # For variant 0xF3 the top byte is the cycle count (see
        # build_matrix_record); for the other variants flags is the
        # third byte, which the OEM always sends as 0.
        flags = (
            (hardware_code_value >> 24) & 0xFF
            if low_byte == 0xF3
            else (hardware_code_value >> 16) & 0xFF
        )
        return {
            "type": low_byte,
            "code": (hardware_code_value >> 8) & 0xFF,
            "flags": flags,
        }
    return None


def parse_matrix_payload(payload: bytes) -> dict[int, dict[str, int] | int]:
    """Parse a matrix payload into an index->function mapping.

    LWKB records (the format this app sends) are decoded first.  Payloads
    that do not look like LWKB fall back to the legacy heuristic:
    6-byte ``(type, code, flags, 0, 0, 0)`` records, then 3-byte records.
    Returns dict keyed by slot position in the record list.
    """
    data = bytes(payload)
    if len(data) >= 6:
        lwkb: dict[int, dict[str, int] | int] = {}
        decoded = 0
        for record_index in range(min(len(data) // 6, MATRIX_RECORDS)):
            record_bytes = data[record_index * 6 : (record_index + 1) * 6]
            if record_bytes == bytes(6):
                continue
            value = _decode_lwkb_record(record_bytes)
            if value is not None:
                lwkb[record_index] = value
                decoded += 1
        if decoded:
            return lwkb
    data = bytes(payload)
    # strip trailing zero padding for heuristic, but keep minimum
    # Try 6-byte records first when length is divisible/reasonable.
    records: dict[int, dict[str, int] | int] = {}
    if len(data) >= 6:
        # Heuristic: if bytes at positions 3..5 are mostly zero, treat as 6-byte records.
        six_byte_record_count = 0
        total = min(len(data) // 6, 126)
        for record_index in range(total):
            record_bytes = data[record_index * 6 : (record_index + 1) * 6]
            if len(record_bytes) == 6 and record_bytes[3:6] == b"\x00\x00\x00":
                six_byte_record_count += 1
        if total > 0 and six_byte_record_count >= max(1, total // 2):
            for record_index in range(total):
                record_bytes = data[record_index * 6 : (record_index + 1) * 6]
                if len(record_bytes) < 6:
                    break
                record_type, code, flags = record_bytes[0], record_bytes[1], record_bytes[2]
                if record_type == 0 and code == 0 and flags == 0:
                    # Could be empty slot; keep as standard 0
                    records[record_index] = {"type": 0x02, "code": 0x00, "flags": 0}
                else:
                    records[record_index] = {"type": record_type, "code": code, "flags": flags}
            return records
    # Fallback: 3-byte records
    total3 = min(len(data) // 3, 126)
    for record_index in range(total3):
        record_bytes = data[record_index * 3 : (record_index + 1) * 3]
        if len(record_bytes) < 3:
            break
        record_type, code, flags = record_bytes[0], record_bytes[1], record_bytes[2]
        records[record_index] = {"type": record_type, "code": code, "flags": flags}
    return records


def probe_device(fd) -> dict[str, Any]:
    """Passively probe the device and record safe read-only evidence.

    This does NOT write config-changing commands. It drains pending reports and
    issues the documented read-only matrix query (A0 02 00 01), recording the
    raw response. The response observed on GK65 C0C2 is an ack/status packet,
    not a full keymap dump; callers must not treat it as keymap data.
    """
    evidence: dict[str, Any] = {
        "vid": VID,
        "pid": PID,
        "passive_reports": [],
        "matrix_query_reports": [],
        "notes": [],
    }
    drained = reports.drain_reports(fd, quiet_ms=120)
    evidence["passive_reports"] = [report.hex(" ") for report in drained[:10]]

    # Documented candidate read-only query.
    reports.drain_reports(fd, quiet_ms=30)
    reports.write_raw(fd, REPORT_ID_CONFIG, make_matrix_query_generic())
    query_reports: list[bytes] = []
    for _attempt in range(20):
        report = reports.read_report_blocking(fd, timeout_ms=100)
        if report is None:
            if query_reports:
                break
            continue
        query_reports.append(report)
        if len(query_reports) >= 10:
            break
    evidence["matrix_query_reports"] = [
        report.hex(" ") for report in query_reports[:10]
    ]
    if not query_reports:
        evidence["notes"].append("No response to A0 02 00 01 query.")
    else:
        evidence["notes"].append(
            "Received response to A0 02 00 01; on tested hardware this was an ack/status packet, not full keymap data."
        )
    return evidence


def read_keymap(fd, layer: str = "base") -> dict[int, Any]:
    """Read keymap from the keyboard.

    IMPORTANT: The full keymap read protocol is not confirmed on real hardware.
    The documented A0 02 00 01 query returns an ack/status packet on the tested
    GK65 (C0C2) but does not return matrix data. This function therefore refuses
    to guess. It raises RuntimeError with captured evidence.
    """
    evidence = probe_device(fd)
    raise RuntimeError(
        "Real keymap read is not confirmed for this GK65 firmware. "
        "Refusing to fabricate keymap data. "
        f"Probe evidence: passive={len(evidence['passive_reports'])} report(s), "
        f"matrix_query={evidence['matrix_query_reports'][:2]}"
    )


def hardware_code(function_type: int, code: int, flags: int = 0) -> int:
    """Return the 32-bit LWKB hardware code for one key function.

    ``function_type``/``code``/``flags`` use the sloppy65 model numbering
    (Cfg.ini types 0x02 standard VK, 0x04 media, 0x08 hardware), *not* the
    OEM internal entry types.  Raises ``ValueError`` for functions whose
    LWKB encoding is unknown, rather than emitting a guessed record.
    """
    normalized_type = int(function_type) & 0xFF
    normalized_code = int(code) & 0xFF
    normalized_flags = int(flags) & 0xFF
    if normalized_type == 0x02:  # standard virtual key
        if normalized_flags:
            raise ValueError(
                "standard key combinations (non-zero flags) have no "
                "confirmed LWKB encoding in this app's model"
            )
        if normalized_code == VK_FN_PSEUDO:
            return 0xFF  # OEM: Fn key record is 73 ff 00 00 00 00
        if normalized_code == 0xFB:
            return 0xFE  # OEM pseudo-key 0xFB at 0x43a78e (not in catalog)
        if normalized_code in MODIFIER_VK_TO_MASK:
            return 0xFC | (MODIFIER_VK_TO_MASK[normalized_code] << 8)
        if normalized_code == 0x5B:  # VK_LWIN: OEM encodes it as a plain usage 0xE3
            return 0xFC | (0xE3 << 16)
        if normalized_code == 0x5C:  # VK_RWIN: by symmetry with LWin (unproven)
            return 0xFC | (0xE7 << 16)
        hid_usage = VK_TO_HID.get(normalized_code)
        if hid_usage is None:
            raise ValueError(
                f"no HID usage known for virtual key 0x{normalized_code:02X}; "
                "refusing to guess an LWKB record"
            )
        return 0xFC | (hid_usage << 16)
    if normalized_type == 0x04:  # media
        if normalized_flags:
            raise ValueError("media functions with non-zero flags are unsupported")
        try:
            return MEDIA_HARDWARE_CODES[normalized_code]
        except KeyError:
            raise ValueError(
                f"media code 0x{normalized_code:02X} has no LWKB hardware code"
            ) from None
    if normalized_type == 0x08:  # keyboard hardware function
        if normalized_flags:
            raise ValueError(
                "hardware functions with non-zero flags are unsupported"
            )
        try:
            return HARDWARE_FUNCTION_CODES[normalized_code]
        except KeyError:
            raise ValueError(
                f"hardware function 0x{normalized_code:02X} has no LWKB hardware code"
            ) from None
    raise ValueError(f"unsupported key function type 0x{normalized_type:02X}")


def _assignment_parts(value: Any) -> tuple[int, int, int]:
    if isinstance(value, Mapping):
        parts = (
            int(value.get("type", 0x02)),
            int(value.get("code", 0)),
            int(value.get("flags", 0)),
        )
    else:
        parts = (0x02, int(value), 0)
    if isinstance(value, bool) or any(not 0 <= part <= 0xFF for part in parts):
        raise ValueError(f"key function values out of byte range: {value!r}")
    return parts


def build_matrix_record(index: int, value: Any) -> bytes:
    """Build one 6-byte LWKB record ``<idx> <hardware code LE> 00``."""


def build_matrix_record(index: int, value: Any) -> bytes:
    """Build one 6-byte LWKB record ``<idx> <hardware code LE> 00``."""
    matrix_index = int(index)
    function_type, code, flags = _assignment_parts(value)
    if function_type in FUNCTION_MACRO_TYPES:
        if function_type == 0xF3:
            # OEM "specific cycle times" variant: the top byte of the
            # hardware code is the cycle count.  Confirmed by the
            # 2026-12-12 USBPcap capture of an OEM macro-bind Apply
            # (specific times = 1, bound to P/matrix 0x34), whose
            # record is ``34 f3 01 00 01 00``.  Our Play-once bindings
            # carry flags=0, which means a count of 1 here; sending 0
            # ("cycle zero times") was why Play once never played.
            count = flags or 1
            hardware_code_value = function_type | (code << 8) | (count << 24)
        else:
            if flags:
                raise ValueError("macro records with non-zero flags are unsupported")
            hardware_code_value = function_type | (code << 8)
    else:
        hardware_code_value = hardware_code(function_type, code, flags)
    return bytes([matrix_index]) + hardware_code_value.to_bytes(4, "little") + b"\x00"


def build_matrix_payload(assignments: Mapping[int, Any] | None = None) -> bytes:
    """Build the 756-byte base-layer matrix payload (126 six-byte records).

    Slots without an assignment stay all-zero, matching the OEM base
    builder (0x43bac0), which skips entries with no matrix index or with
    an unconvertible function.  A ``None`` assignment (disabled key) also
    leaves the slot all-zero.
    """
    payload_bytes = bytearray(MATRIX_RECORDS * MATRIX_RECORD_SIZE)
    for idx, value in (assignments or {}).items():
        matrix_index = int(idx)
        if not 0 <= matrix_index < MATRIX_RECORDS or value is None:
            continue
        off = matrix_index * MATRIX_RECORD_SIZE
        payload_bytes[off:off + MATRIX_RECORD_SIZE] = build_matrix_record(matrix_index, value)
    return bytes(payload_bytes)


def build_fn_matrix_payload(
    assignments: Mapping[int, Any] | None = None,
    physical_indices: Any = (),
) -> bytes:
    """Build the sparse 756-byte Fn-layer payload the OEM sends.

    Matching the OEM Fn builder (0x43bb80): every physical key slot gets
    an ``<idx> 00 00 00 00 00`` placeholder (meaning "firmware default Fn
    function"), and only keys with a custom Fn assignment carry a real
    hardware-code record.  Non-physical slots stay all-zero.
    """
    payload_bytes = bytearray(MATRIX_RECORDS * MATRIX_RECORD_SIZE)
    for idx in physical_indices or ():
        matrix_index = int(idx)
        if 0 <= matrix_index < MATRIX_RECORDS:
            payload_bytes[matrix_index * MATRIX_RECORD_SIZE] = matrix_index
    for idx, value in (assignments or {}).items():
        matrix_index = int(idx)
        if not 0 <= matrix_index < MATRIX_RECORDS or value is None:
            continue
        off = matrix_index * MATRIX_RECORD_SIZE
        payload_bytes[off:off + MATRIX_RECORD_SIZE] = build_matrix_record(matrix_index, value)
    return bytes(payload_bytes)


def build_layer_payload(
    layer: str,
    assignments: Mapping[int, Any] | None = None,
    physical_indices: Any = None,
) -> bytes:
    """Dispatch to the base or sparse-Fn payload builder."""
    if layer == "fn":
        return build_fn_matrix_payload(assignments, physical_indices or ())
    if layer == "base":
        return build_matrix_payload(assignments)
    raise ValueError(f"Unknown layer: {layer}")


def build_matrix_chunk_packet(subcmd: int, chunk_num: int, chunk: bytes) -> bytes:
    """Build one 63-byte SetMatrix report payload.

    Verified on hardware (2026-12-09) for both layers::

        A0 02 04 <chunk 1..14> 0E <layer> <54 data bytes> A5 00 00

    ``layer`` is ``1`` for the base layer and ``2`` for Fn.  This is the
    ``CDevLWKB`` dialect in ``OemDrv.exe``.  The ``CDevKB`` dialect
    (``A0 02 <04|05> ...``) is acknowledged by the device but never applied.
    """
    if not 1 <= chunk_num <= MATRIX_CHUNKS:
        raise ValueError(f"chunk number out of range: {chunk_num}")
    if len(chunk) > MATRIX_CHUNK_DATA:
        raise ValueError(f"chunk too large: {len(chunk)} > {MATRIX_CHUNK_DATA}")
    layer = 2 if subcmd == 0x05 else 1
    packet = (
        bytes([MATRIX_CMD, 0x02, 0x04, chunk_num, 0x0E, layer])
        + bytes(chunk)
        + b"\xA5"
    )
    return packet.ljust(REPORT_SIZE - 1, b"\x00")


def reset_matrix(fd, timeout_ms: int = 1000) -> bytes:
    """Send ``A0 02 03`` (ResetMatrix) and wait for its acknowledgement.

    Observed behaviour (2026-12-09 tests, 2026-12-11 OEM USB capture):
    this restores the firmware's factory matrix.  It is **not** a commit
    step for custom writes — the OEM's normal Apply never sends it, and a
    custom Fn remap followed by ResetMatrix returned to factory Fn
    behaviour.  Do not send it after custom writes.

    SAFETY: requires ``GK65_ALLOW_HARDWARE_WRITE=1``.
    """
    if not reports.hardware_writes_enabled():
        raise RuntimeError(
            "Refusing to send ResetMatrix to real hardware: "
            "set GK65_ALLOW_HARDWARE_WRITE=1 for explicitly approved operations."
        )
    reports.write_raw(fd, REPORT_ID_CONFIG, MATRIX_COMMIT)
    ack = reports.read_report_blocking(fd, timeout_ms=timeout_ms)
    if ack is None:
        raise RuntimeError("GK65 did not acknowledge ResetMatrix")
    return ack


def write_keymap(
    fd,
    layer: str | int,
    assignments: Mapping[int, Any],
    physical_indices: Any = None,
) -> list[bytes]:
    """Write one keymap layer using the OEM SetMatrix sequence.

    Returns the acknowledgement report for each of the 14 chunks. The GK65
    has no configuration read-back, so these acknowledgements are the only
    evidence the device accepted the data.

    The base layer takes the full assignment table.  The Fn layer takes
    only the custom Fn assignments (sparse); pass ``physical_indices``
    (every physical key's matrix index) so untouched keys are sent as
    ``<idx> 00...`` placeholders, exactly as the OEM Fn builder emits.
    No ``ResetMatrix`` is sent: the OEM Apply never sends it, and it
    restores the factory matrix rather than committing custom writes.

    SAFETY: disabled by default. Requires ``GK65_ALLOW_HARDWARE_WRITE=1`` and
    an explicit approval for supervised hardware experiments. Every one of the
    14 chunks must be acknowledged by the device.
    """
    if not reports.hardware_writes_enabled():
        raise RuntimeError(
            "Refusing to write keymap to real hardware: protocol not verified on this device. "
            "Set GK65_ALLOW_HARDWARE_WRITE=1 only for explicitly approved, supervised experiments."
        )
    if isinstance(layer, str):
        subcmd = LAYER_TO_SUBCMD.get(layer)
        if subcmd is None:
            raise ValueError(f"Unknown layer: {layer}")
    else:
        subcmd = int(layer)

    layer_name = "fn" if subcmd == 0x05 else "base"
    payload = build_layer_payload(layer_name, assignments, physical_indices)
    chunks = [
        payload[i:i + MATRIX_CHUNK_DATA]
        for i in range(0, len(payload), MATRIX_CHUNK_DATA)
    ]
    acks: list[bytes] = []
    for chunk_num, chunk in enumerate(chunks, start=1):
        packet = build_matrix_chunk_packet(subcmd, chunk_num, chunk)
        reports.write_raw(fd, REPORT_ID_CONFIG, packet)
        ack = reports._read_echo_ack(fd, bytes([REPORT_ID_CONFIG]) + packet)
        if ack is None:
            raise RuntimeError(
                f"GK65 did not acknowledge matrix chunk {chunk_num}/{len(chunks)}"
            )
        acks.append(ack)
    return acks
