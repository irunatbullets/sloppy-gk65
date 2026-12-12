"""Live-input readout: evdev parsing and key naming (no hardware)."""

import struct

from gk65.input_monitor import (
    EVENT_KEY,
    KEY_PRESS,
    KEY_RELEASE,
    InputMonitor,
    key_name,
    parse_input_events,
)


def _event(code: int, value: int, ev_type: int = EVENT_KEY) -> bytes:
    return struct.pack("<qqHHi", 0, 0, ev_type, code, value)


def test_parse_input_events():
    data = _event(59, KEY_PRESS) + _event(59, KEY_RELEASE) + _event(1, 0, ev_type=0)
    assert parse_input_events(data) == [
        (EVENT_KEY, 59, KEY_PRESS),
        (EVENT_KEY, 59, KEY_RELEASE),
        (0, 1, 0),
    ]


def test_parse_ignores_partial_tail():
    data = _event(30, KEY_PRESS) + b"\x01\x02\x03"
    assert parse_input_events(data) == [(EVENT_KEY, 30, KEY_PRESS)]


def test_key_names_for_fn_outputs():
    # Fn+1 arrives from the firmware as plain F1; Esc/Grave/arrows too.
    assert key_name(59) == "F1"
    assert key_name(41) == "`"
    assert key_name(1) == "Esc"
    assert key_name(103) == "Up"
    assert key_name(42) == "Left Shift"
    assert key_name(9999) == "Key 9999"


def test_pick_devices_prefers_input_remapper_mirror():
    from gk65.input_monitor import _pick_event_devices

    entries = [
        ("/dev/input/event20", "usb-0000:66:00.3-2/input0", "RY Micro Geeky GK65"),
        ("/dev/input/event21", "usb-0000:66:00.3-2/input1", "RY Micro Geeky GK65"),
        ("/dev/input/event22", "usb-0000:66:00.3-2/input1", "RY Micro Geeky GK65 Mouse"),
        ("/dev/input/event24", "input-remapper/usb-0000:66:00.3-2/input0", "RY Micro Geeky GK65"),
    ]
    # input0 grabbed by input-remapper -> mirror wins; input1 keyboard and
    # mouse collections are picked independently from the real devices.
    assert _pick_event_devices(entries) == [
        "/dev/input/event24",
        "/dev/input/event21",
        "/dev/input/event22",
    ]


def test_monitor_with_no_devices_opens_nothing():
    monitor = InputMonitor(lambda name, value, code: None, device_paths=[])
    assert monitor.start() == 0
    assert not monitor.is_running
    monitor.stop()  # must be safe when never started
