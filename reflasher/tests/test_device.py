"""Pure-logic tests for device discovery (no hardware access)."""
from __future__ import annotations

from gk65_reflash.device import (
    HidInterface,
    classify_descriptor,
    ids_from_hid_id,
    parse_uevent,
)


def test_parse_uevent_extracts_values():
    text = "HID_ID=0003:00003532:0000C0C2\nHID_NAME=Geeky GK65\nDRIVER=hid-generic\n"
    values = parse_uevent(text)
    assert values["HID_ID"] == "0003:00003532:0000C0C2"
    assert values["HID_NAME"] == "Geeky GK65"
    assert values["DRIVER"] == "hid-generic"


def test_ids_from_hid_id():
    assert ids_from_hid_id("0003:00003532:0000C0C2") == (0x3532, 0xC0C2)
    assert ids_from_hid_id("0003:0000352D:00001101") == (0x352D, 0x1101)
    assert ids_from_hid_id("bad") is None
    assert ids_from_hid_id("0003:zz:0000") is None


def test_classify_descriptor_detects_vendor_collection():
    descriptor = b"\x05\x01\x09\x06\xa1\x01\x85\x04\x06\x00\xff\x09\x00\xa1\x01"
    has_report_4, has_vendor = classify_descriptor(descriptor)
    assert has_report_4
    assert has_vendor


def test_classify_descriptor_keyboard_only():
    descriptor = b"\x05\x01\x09\x06\xa1\x01\x05\x07\x19\xe0\x29\xe7"
    has_report_4, has_vendor = classify_descriptor(descriptor)
    assert not has_report_4
    assert not has_vendor


def test_interface_identity_and_vendor_config():
    interface = HidInterface(
        path="/dev/hidraw4",
        vid=0x3532,
        pid=0xC0C2,
        name="Geeky GK65",
        phys="usb-1",
        has_report_id_4=True,
        has_vendor_page=True,
    )
    assert interface.identity == "GK65 application"
    assert interface.is_vendor_config
    assert interface.to_dict()["vendor_config"] is True

    keyboard = HidInterface(
        path="/dev/hidraw3",
        vid=0x3532,
        pid=0xC0C2,
        name="Geeky GK65",
        phys="usb-1",
        has_report_id_4=False,
        has_vendor_page=False,
    )
    assert not keyboard.is_vendor_config
    assert keyboard.identity == "GK65 application"
