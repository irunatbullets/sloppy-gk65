#!/usr/bin/env python3
"""GK65 matrix recovery experiments (2026-12-09 sequences, kept for history).

The reset-first / reset-last orders below were the Dec 9 experiments that
led to the (incorrect at the time) belief that ResetMatrix commits the Fn
table.  The 2026-12-11 OEM USB capture shows a normal Apply is: LED, base
matrix, sparse Fn matrix, and no ResetMatrix.  Prefer
``./gk65 --factory-reset --allow-write`` for an actual restore; the reset
modes here remain only as clearly-labelled experiments.

Requires GK65_ALLOW_HARDWARE_WRITE=1. No firmware is touched.
"""
from __future__ import annotations

import os
import sys
import time

os.environ.setdefault("GK65_ALLOW_HARDWARE_WRITE", "1")

from gk65 import transport  # noqa: E402
from gk65.backend import HardwareKeyboardBackend  # noqa: E402
from gk65.model.keymap import LAYER_BASE, LAYER_FN, Keymap  # noqa: E402
from gk65.model.layout import gk65_layout  # noqa: E402

RESET_MATRIX = bytes([0xA0, 0x02, 0x03])


def send_reset(fd) -> bool:
    transport.write_raw(fd, transport.REPORT_ID_CONFIG, RESET_MATRIX)
    ack = transport.read_reports_blocking(fd, timeout_ms=1000)
    print(f"ResetMatrix ack: {ack.hex(' ') if ack else 'NONE'}")
    return ack is not None


def write_layers(backend, keymap) -> tuple[int, int]:
    backend.write_keymap(keymap.assignments(LAYER_BASE), LAYER_BASE)
    base_acks = backend.last_write_acks.get(LAYER_BASE, ())
    print(f"base: {len(base_acks)} chunk acknowledgement(s)")
    time.sleep(0.05)
    # Sparse Fn (factory = no overrides): placeholders only, as the OEM sends.
    backend.write_keymap(
        keymap.override_assignments(LAYER_FN),
        LAYER_FN,
        physical_indices=[key.matrix_index for key in keymap.layout],
    )
    fn_acks = backend.last_write_acks.get(LAYER_FN, ())
    print(f"fn: {len(fn_acks)} chunk acknowledgement(s)")
    return len(base_acks), len(fn_acks)


def main() -> int:
    order = sys.argv[1] if len(sys.argv) > 1 else "reset-first"
    backend = HardwareKeyboardBackend()
    info = backend.connect()
    fd = backend._fd
    print(f"connected: {info.name} ({info.vendor_id:04x}:{info.product_id:04x}) order={order}")
    try:
        transport.drain_reports(fd, quiet_ms=120)
        keymap = Keymap(gk65_layout())
        if order == "reset-only":
            return 0 if send_reset(fd) else 1
        if order == "reset-first":
            if not send_reset(fd):
                return 1
            time.sleep(0.1)
            base, fn = write_layers(backend, keymap)
        elif order == "reset-last":
            base, fn = write_layers(backend, keymap)
            time.sleep(0.05)
            send_reset(fd)
        elif order == "rewrite-only":
            base, fn = write_layers(backend, keymap)
        else:
            raise SystemExit(f"unknown order: {order}")
        return 0 if base == 14 and fn == 14 else 1
    finally:
        backend.disconnect()


if __name__ == "__main__":
    sys.exit(main())
