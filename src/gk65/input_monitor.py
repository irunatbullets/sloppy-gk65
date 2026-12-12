"""Passive live-input readout for the GK65's own key output.

The keyboard firmware resolves the Fn layer itself, so the host only ever
sees the *result* (e.g. Fn+1 arrives as plain F1).  Listening read-only to
the GK65's evdev nodes therefore shows exactly what a remap does: press
Fn+1 and the readout shows F1 (or whatever your Fn assignment sends).

This module only ever opens devices read-only.  Nothing here writes to
hardware.  The OS thread that reads events calls the callback from a
worker thread; UI code must marshal to its main loop (the window does
this with ``GLib.idle_add``).
"""

from __future__ import annotations

import glob
import os
import select
import struct
import threading
from pathlib import Path
from typing import Callable

#: ``struct input_event`` on 64-bit Linux: two longs, two unsigned shorts,
#: one int (24 bytes, no padding with little-endian standard sizes).
_INPUT_EVENT = struct.Struct("<qqHHi")
EVENT_KEY = 0x01
KEY_RELEASE = 0
KEY_PRESS = 1
KEY_REPEAT = 2

KeyCallback = Callable[[str, int, int], None]  # (key name, evdev value, evdev code)

#: evdev KEY_* code -> short label for the common keys GK65 can send.
KEY_NAMES: dict[int, str] = {
    1: "Esc",
    2: "1", 3: "2", 4: "3", 5: "4", 6: "5", 7: "6", 8: "7", 9: "8",
    10: "9", 11: "0", 12: "-", 13: "=", 14: "Backspace",
    15: "Tab",
    16: "Q", 17: "W", 18: "E", 19: "R", 20: "T", 21: "Y", 22: "U",
    23: "I", 24: "O", 25: "P", 26: "[", 27: "]", 28: "Enter",
    29: "Left Ctrl",
    30: "A", 31: "S", 32: "D", 33: "F", 34: "G", 35: "H", 36: "J",
    37: "K", 38: "L", 39: ";", 40: "'", 41: "`",
    42: "Left Shift", 43: "\\",
    44: "Z", 45: "X", 46: "C", 47: "V", 48: "B", 49: "N", 50: "M",
    51: ",", 52: ".", 53: "/",
    54: "Right Shift", 56: "Left Alt", 57: "Space", 58: "Caps Lock",
    59: "F1", 60: "F2", 61: "F3", 62: "F4", 63: "F5", 64: "F6",
    65: "F7", 66: "F8", 67: "F9", 68: "F10",
    69: "Num Lock", 70: "Scroll Lock",
    71: "Kp7", 72: "Kp8", 73: "Kp9", 74: "Kp-", 75: "Kp4", 76: "Kp5",
    77: "Kp6", 78: "Kp+", 79: "Kp1", 80: "Kp2", 81: "Kp3", 82: "Kp0",
    83: "Kp.",
    87: "F11", 88: "F12",
    97: "Right Ctrl", 100: "Right Alt",
    102: "Home", 103: "Up", 104: "Page Up", 105: "Left", 106: "Right",
    107: "End", 108: "Down", 109: "Page Down", 110: "Insert",
    111: "Delete",
    113: "Mute", 114: "Volume down", 115: "Volume up", 116: "Power",
    119: "Pause",
    125: "Left Meta", 126: "Right Meta", 127: "Menu",
    163: "Next track", 164: "Play/Pause", 165: "Previous track",
    166: "Stop", 167: "Record", 168: "Rewind", 169: "Fast forward",
    272: "Mouse left", 273: "Mouse right", 274: "Mouse middle",
    275: "Mouse side 1", 276: "Mouse side 2",
}


def key_name(code: int) -> str:
    """Return a short label for an evdev KEY code."""
    return KEY_NAMES.get(int(code), f"Key {int(code)}")


def parse_input_events(data: bytes) -> list[tuple[int, int, int]]:
    """Parse raw evdev bytes into ``(type, code, value)`` triples."""
    events: list[tuple[int, int, int]] = []
    usable = len(data) - (len(data) % _INPUT_EVENT.size)
    for offset in range(0, usable, _INPUT_EVENT.size):
        _sec, _usec, ev_type, code, value = _INPUT_EVENT.unpack_from(data, offset)
        events.append((ev_type, code, value))
    return events


def _pick_event_devices(
    entries: list[tuple[str, str, str]],
) -> list[str]:
    """Pick one evdev node per physical interface from ``(path, phys, name)``.

    input-remapper may grab the real keyboard (EVIOCGrab): while grabbed,
    only the grabber receives events and other readers of the real nodes
    starve — the events reappear on input-remapper's virtual mirror
    device.  Prefer the mirror when one exists for an interface, else
    the real USB device.  Mouse and keyboard collections on the same
    interface are picked independently.
    """
    best: dict[tuple[str, bool], tuple[int, str]] = {}
    for path, phys, name in entries:
        suffix = phys.rsplit("/", 1)[-1] if phys else path
        is_mouse = "mouse" in name.lower()
        is_mirror = phys.startswith("input-remapper/")
        rank = 0 if is_mirror else 1
        key = (suffix, is_mouse)
        if key not in best or rank < best[key][0]:
            best[key] = (rank, path)
    return [best[key][1] for key in sorted(best)]


def find_gk65_event_devices() -> list[str]:
    """Return evdev nodes to listen to for the GK65 keyboard.

    Matches sysfs input devices whose name mentions the GK65, preferring
    input-remapper mirrors over the real nodes (see ``_pick_event_devices``).
    """
    entries: list[tuple[str, str, str]] = []
    for device_dir in sorted(glob.glob("/sys/class/input/event*/device")):
        try:
            name = Path(device_dir, "name").read_text(errors="ignore").strip()
            phys = Path(device_dir, "phys").read_text(errors="ignore").strip()
        except OSError:
            continue
        if "Geeky" not in name and "GK65" not in name:
            continue
        if not (phys.startswith("usb-") or phys.startswith("input-remapper/")):
            continue
        event_name = Path(device_dir).parent.name
        path = f"/dev/input/{event_name}"
        if os.path.exists(path):
            entries.append((path, phys, name))
    devices = _pick_event_devices(entries)
    # Fall back to the standard hidraw-adjacent by-id keyboard nodes.
    if not devices:
        for path in sorted(glob.glob("/dev/input/by-id/*-event-kbd")):
            try:
                devices.append(os.path.realpath(path))
            except OSError:
                continue
    return devices


class InputMonitor:
    """Read-only evdev listener calling back on key events (worker thread)."""

    def __init__(self, on_key: KeyCallback, device_paths: list[str] | None = None):
        self._on_key = on_key
        self._device_paths = device_paths
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._fds: list[int] = []
        self._opened_paths: list[str] = []

    @property
    def opened_paths(self) -> list[str]:
        """Device paths successfully opened by the last ``start()``."""
        return list(self._opened_paths)

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> int:
        """Open the GK65 event devices and start listening.

        Returns the number of devices opened (0 = none found/openable).
        """
        if self.is_running:
            return len(self._fds)
        paths = (
            list(self._device_paths)
            if self._device_paths is not None
            else find_gk65_event_devices()
        )
        self._fds = []
        self._opened_paths = []
        for path in paths:
            try:
                self._fds.append(os.open(path, os.O_RDONLY | os.O_NONBLOCK))
                self._opened_paths.append(path)
            except OSError:
                continue
        if not self._fds:
            return 0
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="gk65-input-monitor", daemon=True
        )
        self._thread.start()
        return len(self._fds)

    def stop(self) -> None:
        self._stop.set()
        for fd in self._fds:
            try:
                os.close(fd)
            except OSError:
                pass
        self._fds = []
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _run(self) -> None:
        fds = list(self._fds)
        if not fds:
            return
        buffers: dict[int, bytes] = {}
        while not self._stop.is_set():
            try:
                readable, _, _ = select.select(fds, [], [], 0.2)
            except (OSError, ValueError):
                break
            for fd in readable:
                try:
                    data = os.read(fd, 4096)
                except OSError:
                    continue
                # Keep any partial trailing record for the next read.
                buf = buffers.get(fd, b"") + data
                usable = len(buf) - (len(buf) % _INPUT_EVENT.size)
                buffers[fd] = buf[usable:]
                for ev_type, code, value in parse_input_events(buf[:usable]):
                    if ev_type == EVENT_KEY:
                        self._on_key(key_name(code), value, code)
