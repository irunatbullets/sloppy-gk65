#!/usr/bin/env python3
"""GK65 matrix mapping test (diagnostic).

Writes a temporary base matrix where every matrix index i sends HID usage
``0x04 + i``. Pressing a physical key then reveals its real matrix index
(``index = usage - 0x04``) in an evdev capture. Afterwards the factory base
matrix is restored.

Requires ``GK65_ALLOW_HARDWARE_WRITE=1`` and a user at the keyboard.

Usage:
    GK65_ALLOW_HARDWARE_WRITE=1 PYTHONPATH=src \
        python3 docs/firmware-recovery/tools/matrix_map_test.py [seconds]
"""
from __future__ import annotations

import os
import sys
import time

os.environ.setdefault("GK65_ALLOW_HARDWARE_WRITE", "1")

from gk65 import transport  # noqa: E402
from gk65.backend import HardwareKeyboardBackend  # noqa: E402
from gk65.model.keymap import LAYER_BASE, Keymap  # noqa: E402
from gk65.model.layout import gk65_layout  # noqa: E402

EV_KEY = 1
EV_MSC = 4


def send_identity_matrix(backend) -> None:
    payload = bytearray(transport.MATRIX_RECORDS * transport.MATRIX_RECORD_SIZE)
    for index in range(transport.MATRIX_RECORDS):
        off = index * transport.MATRIX_RECORD_SIZE
        payload[off:off + 6] = bytes(
            [index, (0x04 + index) & 0xFF, 0x02, 0x00, 0x00, 0x00]
        )
    fd = backend._fd
    chunks = [
        bytes(payload[i:i + transport.MATRIX_CHUNK_DATA])
        for i in range(0, len(payload), transport.MATRIX_CHUNK_DATA)
    ]
    for number, chunk in enumerate(chunks, start=1):
        transport.write_raw(
            fd, transport.REPORT_ID_CONFIG,
            transport.build_matrix_chunk_packet(0x04, number, chunk),
        )
        if transport.read_reports_blocking(fd, timeout_ms=500) is None:
            raise RuntimeError(f"chunk {number} not acknowledged")


def restore_factory(backend) -> None:
    keymap = Keymap(gk65_layout())
    backend.write_keymap(keymap.assignments(LAYER_BASE), LAYER_BASE)


def capture(seconds: int) -> dict[int, int]:
    """Read raw HID keyboard reports and count usages in the 6-key array."""
    fd = os.open("/dev/hidraw3", os.O_RDONLY | os.O_NONBLOCK)
    seen: dict[int, int] = {}
    end = time.time() + seconds
    try:
        while time.time() < end:
            try:
                data = os.read(fd, 64)
            except BlockingIOError:
                time.sleep(0.005)
                continue
            # Boot keyboard report: modifier, reserved, then six usage bytes.
            for usage in data[2:8]:
                if usage:
                    seen[usage] = seen.get(usage, 0) + 1
    finally:
        os.close(fd)
    return seen


def main() -> int:
    seconds = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    backend = HardwareKeyboardBackend()
    info = backend.connect()
    print(f"connected: {info.name} ({info.vendor_id:04x}:{info.product_id:04x})")
    try:
        send_identity_matrix(backend)
        print(f"identity matrix written. Press keys for {seconds}s...")
        events = capture(seconds)
        print("captured HID usages (usage: count), expected usage = 0x04 + index:")
        for usage, count in sorted(events.items()):
            index = usage - 0x04
            print(f"  usage 0x{usage:02x} ({count}x) -> matrix index {index}"
                  f"{' (in range)' if 0 <= index < 126 else ' (unexpected)'}")
    finally:
        restore_factory(backend)
        print("factory base matrix restored")
        backend.disconnect()
    return 0


if __name__ == "__main__":
    sys.exit(main())
