"""Offline tests for the macro payload encoding recovered from OemDrv.exe.

No hardware is used.  The layout is checked against the decompiled OEM
serialiser (``FUN_0043b740``); see docs/protocol.md.
"""

import pytest

from gk65.macro_protocol import (
    MACRO_HEADER,
    MacroEncodingError,
    encode_delay,
    encode_macro,
    vk_to_hid,
)


def test_header_is_31_bytes():
    assert len(MACRO_HEADER) == 31
    assert MACRO_HEADER[0] == 0x01
    assert MACRO_HEADER[1:] == bytes(30)


def test_empty_macro_is_header_only():
    assert encode_macro({"steps": []}) == MACRO_HEADER


def test_combo_step_wraps_key_with_modifiers():
    # Ctrl+C: modifier down, key down, key up, modifier up.
    macro = {"steps": [{"type": "key", "keycode": 0x43, "modifiers": [0x11]}]}
    payload = encode_macro(macro)
    assert payload[31:] == bytes([0x02, 0xE0, 0x02, 0x06, 0x03, 0x06, 0x03, 0xE0])
    # Ctrl+Shift+A wraps in both modifiers, released in reverse.
    macro = {
        "steps": [
            {"type": "key", "keycode": 0x41, "modifiers": [0x11, 0x10]}
        ]
    }
    payload = encode_macro(macro)
    assert payload[31:] == bytes(
        [0x02, 0xE0, 0x02, 0xE1, 0x02, 0x04, 0x03, 0x04, 0x03, 0xE1, 0x03, 0xE0]
    )


def test_key_step_down_hold_up():
    payload = encode_macro(
        {"steps": [{"type": "key", "keycode": 0x41, "hold_ms": 0x0123}]}
    )
    assert payload[31:] == bytes([0x02, 0x04, 0x01, 0x01, 0x23, 0x03, 0x04])


def test_key_step_without_hold():
    payload = encode_macro({"steps": [{"type": "key", "keycode": 0x1B}]})
    assert payload[31:] == bytes([0x02, 0x29, 0x03, 0x29])


def test_delay_step():
    payload = encode_macro({"steps": [{"type": "delay", "duration_ms": 0x1234}]})
    assert payload[31:] == bytes([0x01, 0x12, 0x34])


def test_zero_delay_is_omitted():
    assert encode_macro({"steps": [{"type": "delay", "duration_ms": 0}]}) == MACRO_HEADER


def test_modifier_mapping():
    assert vk_to_hid(0xA0) == 0xE1  # left shift
    assert vk_to_hid(0x10) == 0xE1  # generic shift
    assert vk_to_hid(0xA2) == 0xE0  # left control
    assert vk_to_hid(0x5B) == 0xE3  # left windows


def test_unknown_key_raises():
    with pytest.raises(MacroEncodingError):
        encode_macro({"steps": [{"type": "key", "keycode": 0xFA}]})  # Fn


def test_delay_too_large_raises():
    with pytest.raises(MacroEncodingError):
        encode_delay(0x10000)


def test_unknown_step_type_raises():
    with pytest.raises(MacroEncodingError):
        encode_macro({"steps": [{"type": "mouse"}]})


def test_missing_steps_raises():
    with pytest.raises(MacroEncodingError):
        encode_macro({})
