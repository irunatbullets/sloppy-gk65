"""Tests for HID report framing."""
from __future__ import annotations

import pytest

from gk65_reflash.protocol import (
    ProtocolError,
    frame_report,
    payload_size,
    unframe_report,
)


def test_app_frame_is_64_bytes():
    frame = frame_report(0x04, b"\xA5\x01")
    assert len(frame) == 64
    assert frame[0] == 0x04
    assert frame[1:3] == b"\xA5\x01"
    assert frame[3:] == bytes(61)


def test_boot_frame_is_65_bytes():
    frame = frame_report(0x00, bytes(range(64)))
    assert len(frame) == 65
    assert frame[0] == 0x00
    assert frame[1:] == bytes(range(64))


def test_payload_sizes():
    assert payload_size(0x04) == 63
    assert payload_size(0x00) == 64
    with pytest.raises(ProtocolError):
        payload_size(0x01)


def test_rejects_oversized_payload():
    with pytest.raises(ProtocolError):
        frame_report(0x04, bytes(64))
    with pytest.raises(ProtocolError):
        frame_report(0x00, bytes(65))


def test_unframe_roundtrip():
    report_id, payload = unframe_report(frame_report(0x04, b"\x01\x02"))
    assert report_id == 0x04
    assert payload[:2] == b"\x01\x02"
    assert len(payload) == 63


def test_unframe_rejects_short():
    with pytest.raises(ProtocolError):
        unframe_report(b"\x04")
