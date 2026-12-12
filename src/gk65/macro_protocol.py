"""Macro payload encoding for the GK65, recovered from ``OemDrv.exe``.

The original utility serialises a macro with ``FUN_0043b740`` and uploads the
result with the ``A8`` command (see :mod:`gk65.transport`).  The byte layout
below comes from Ghidra decompilation of that function (2026-12-08).

A payload is a 31-byte header followed by short event records::

    header: 01 00 00 ... 00            (31 bytes; the trailing 30 are not understood)
    key:    02 <hid usage>             key down
            01 <delay hi> <delay lo>   optional hold time (milliseconds)
            03 <hid usage>             key up
    delay:  01 <hi> <lo>               explicit pause (milliseconds)

The OEM also emits records ``04``/``05`` (mouse buttons), ``06`` (mouse
movement), and ``08``/``09`` (wheel) for non-keyboard macro steps.  The native
macro model only contains keys and delays today, so those are documented in
``docs/protocol.md`` but not produced here.

Confidence: the header, the record tags and the delay encoding are directly
visible in the decompiled code.  Which tag means "down" versus "up" is
inferred from the HID usage semantics (``02`` carries the usage first in a
press/release pair); it has not been verified against the device.

Nothing in this module talks to hardware.
"""

from __future__ import annotations

from typing import Any, Mapping

#: 31-byte payload header emitted by the OEM serialiser: ``01`` + 30 zeroes.
MACRO_HEADER = bytes([0x01]) + bytes(30)

EVENT_DELAY = 0x01
EVENT_KEY_DOWN = 0x02
EVENT_KEY_UP = 0x03
EVENT_MOUSE_DOWN = 0x04
EVENT_MOUSE_UP = 0x05
EVENT_MOUSE_MOVE = 0x06
EVENT_WHEEL_UP = 0x08
EVENT_WHEEL_DOWN = 0x09

#: Windows virtual-key code -> HID usage, extracted from the 105-entry pair
#: table at ``0x59ceb8`` in ``OemDrv.exe`` (entries are ``(hid, vk)``).
#: The generic modifier codes ``VK_SHIFT``/``VK_CONTROL``/``VK_MENU`` are not
#: in the table; the OEM maps them explicitly to left-hand HID usages.
VK_TO_HID: dict[int, int] = {
    0xE2: 0x64,
    0x1B: 0x29,
    0x70: 0x3A,
    0x71: 0x3B,
    0x72: 0x3C,
    0x73: 0x3D,
    0x74: 0x3E,
    0x75: 0x3F,
    0x76: 0x40,
    0x77: 0x41,
    0x78: 0x42,
    0x79: 0x43,
    0x7A: 0x44,
    0x7B: 0x45,
    0x41: 0x04,
    0x42: 0x05,
    0x43: 0x06,
    0x44: 0x07,
    0x45: 0x08,
    0x46: 0x09,
    0x47: 0x0A,
    0x48: 0x0B,
    0x49: 0x0C,
    0x4A: 0x0D,
    0x4B: 0x0E,
    0x4C: 0x0F,
    0x4D: 0x10,
    0x4E: 0x11,
    0x4F: 0x12,
    0x50: 0x13,
    0x51: 0x14,
    0x52: 0x15,
    0x53: 0x16,
    0x54: 0x17,
    0x55: 0x18,
    0x56: 0x19,
    0x57: 0x1A,
    0x58: 0x1B,
    0x59: 0x1C,
    0x5A: 0x1D,
    0x31: 0x1E,
    0x32: 0x1F,
    0x33: 0x20,
    0x34: 0x21,
    0x35: 0x22,
    0x36: 0x23,
    0x37: 0x24,
    0x38: 0x25,
    0x39: 0x26,
    0x30: 0x27,
    0x09: 0x2B,
    0x14: 0x39,
    0x0D: 0x28,
    0x08: 0x2A,
    0x20: 0x2C,
    0xDB: 0x2F,
    0xDD: 0x30,
    0xDC: 0x31,
    0xBA: 0x33,
    0xDE: 0x34,
    0xBC: 0x36,
    0xBE: 0x37,
    0xBF: 0x38,
    0xC0: 0x35,
    0xBB: 0x2E,
    0xBD: 0x2D,
    0x2C: 0x46,
    0x91: 0x47,
    0x13: 0x48,
    0x2D: 0x49,
    0x24: 0x4A,
    0x21: 0x4B,
    0x2E: 0x4C,
    0x23: 0x4D,
    0x22: 0x4E,
    0x26: 0x52,
    0x28: 0x51,
    0x25: 0x50,
    0x27: 0x4F,
    0x61: 0x59,
    0x62: 0x5A,
    0x63: 0x5B,
    0x64: 0x5C,
    0x65: 0x5D,
    0x66: 0x5E,
    0x67: 0x5F,
    0x68: 0x60,
    0x69: 0x61,
    0x60: 0x62,
    0x6B: 0x57,
    0x6D: 0x56,
    0x6A: 0x55,
    0x6F: 0x54,
    0x90: 0x53,
    0xFD: 0x58,
    0x6E: 0x63,
    0xA2: 0xE0,
    0xA0: 0xE1,
    0xA4: 0xE2,
    0x5B: 0xE3,
    0xA3: 0xE4,
    0xA1: 0xE5,
    0xA5: 0xE6,
    0x5C: 0xE7,
    0x5D: 0x65,
    # Generic modifiers, mapped explicitly by the OEM switch.
    0x10: 0xE1,  # VK_SHIFT   -> Left Shift
    0x11: 0xE0,  # VK_CONTROL -> Left Control
    0x12: 0xE2,  # VK_MENU    -> Left Alt
}

MAX_DELAY_MS = 0xFFFF


class MacroEncodingError(ValueError):
    """Raised when a macro cannot be encoded for the GK65."""


def encode_delay(milliseconds: int) -> bytes:
    """Encode a delay as ``01 <hi> <lo>`` (16-bit big-endian)."""
    value = int(milliseconds)
    if not 0 <= value <= MAX_DELAY_MS:
        raise MacroEncodingError(
            f"delay must be between 0 and {MAX_DELAY_MS} ms, got {value}"
        )
    return bytes([EVENT_DELAY, (value >> 8) & 0xFF, value & 0xFF])


def vk_to_hid(keycode: int) -> int:
    """Translate a Windows virtual-key code to a HID usage byte."""
    try:
        return VK_TO_HID[int(keycode)]
    except (KeyError, TypeError, ValueError) as exc:
        raise MacroEncodingError(
            f"no HID usage known for virtual key 0x{int(keycode):02X}"
        ) from exc


def encode_macro(macro: Mapping[str, Any]) -> bytes:
    """Serialise one macro (as stored by the app) into the OEM ``A8`` payload.

    ``macro`` is the JSON-shaped mapping produced by
    :meth:`gk65.model.macro.Macro.to_dict`: it must contain a ``steps`` list
    whose entries are ``{"type": "key", "keycode": ..., "hold_ms": ...}`` or
    ``{"type": "delay", "duration_ms": ...}``.

    A key step becomes key-down, the hold delay (when non-zero), key-up.
    The macro loop policy is not represented: the meaning of the header bytes
    is not understood well enough to encode it.
    """
    if not isinstance(macro, Mapping):
        raise MacroEncodingError("macro must be a mapping")
    steps = macro.get("steps")
    if not isinstance(steps, list):
        raise MacroEncodingError("macro steps must be a list")

    payload = bytearray(MACRO_HEADER)
    for index, step in enumerate(steps):
        if not isinstance(step, Mapping):
            raise MacroEncodingError(f"step {index} must be a mapping")
        kind = step.get("type")
        if kind == "key":
            try:
                keycode = int(step["keycode"])
            except (KeyError, TypeError, ValueError) as exc:
                raise MacroEncodingError(f"step {index} has no valid keycode") from exc
            hold = int(step.get("hold_ms", 0))
            usage = vk_to_hid(keycode)
            # Modifiers held around the key press (combo steps):
            # modifier downs, key down, hold, key up, modifier ups.
            mod_usages: list[int] = []
            for raw_modifier in step.get("modifiers", ()) or ():
                try:
                    mod_usages.append(vk_to_hid(int(raw_modifier)))
                except (TypeError, ValueError) as exc:
                    raise MacroEncodingError(
                        f"step {index} has invalid modifier: {raw_modifier!r}"
                    ) from exc
            for mod_usage in mod_usages:
                payload += bytes([EVENT_KEY_DOWN, mod_usage])
            payload += bytes([EVENT_KEY_DOWN, usage])
            if hold:
                payload += encode_delay(hold)
            payload += bytes([EVENT_KEY_UP, usage])
            for mod_usage in reversed(mod_usages):
                payload += bytes([EVENT_KEY_UP, mod_usage])
        elif kind == "delay":
            try:
                duration = int(step["duration_ms"])
            except (KeyError, TypeError, ValueError) as exc:
                raise MacroEncodingError(
                    f"step {index} has no valid duration"
                ) from exc
            if duration:
                payload += encode_delay(duration)
        else:
            raise MacroEncodingError(f"step {index} has unknown type: {kind!r}")
    return bytes(payload)
