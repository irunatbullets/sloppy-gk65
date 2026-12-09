"""Tests for the gated bootloader entry (no hardware access)."""
from __future__ import annotations

import pytest

from gk65_reflash.bootloader import (
    BootloaderError,
    build_to_bootloader_report,
    send_to_bootloader,
)
from gk65_reflash.device import HidInterface


def _interface(vid: int = 0x3532, pid: int = 0xC0C2, vendor: bool = True) -> HidInterface:
    return HidInterface(
        path="/dev/hidraw-test",
        vid=vid,
        pid=pid,
        name="test",
        phys="test",
        has_report_id_4=vendor,
        has_vendor_page=vendor,
    )


def test_report_shape():
    report = build_to_bootloader_report()
    assert len(report) == 64
    assert report[0] == 0x04  # vendor config report ID
    assert report[1:3] == b"\xA5\x01"
    assert report[3:] == bytes(61)


def test_refuses_without_allow():
    with pytest.raises(BootloaderError, match="allow=True"):
        send_to_bootloader(_interface(), allow=False)


def test_refuses_wrong_device():
    with pytest.raises(BootloaderError, match="not a GK65"):
        send_to_bootloader(_interface(vid=0x1234, pid=0x5678), allow=True)


def test_refuses_non_vendor_collection():
    with pytest.raises(BootloaderError, match="vendor config"):
        send_to_bootloader(_interface(vendor=False), allow=True)
