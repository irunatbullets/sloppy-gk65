"""Lighting wire operations."""

from __future__ import annotations

from typing import Any, Mapping

from . import reports
from .constants import REPORT_ID_CONFIG


def read_lighting(fd) -> dict[str, Any] | None:
    """Read lighting from device.

    Lighting read protocol is not confirmed. Avoid speculative control writes.
    """
    raise RuntimeError(
        "Real lighting read is not confirmed for this GK65 firmware; refusing speculative HID lighting reads."
    )


def write_lighting(fd, lighting: Mapping[str, Any]) -> None:
    """Send the main LED parameters (``AE 01 ...``) to the device.

    Packet layout confirmed from ``OemDrv.exe`` ``SetLED`` (``0x4382b0``);
    the argument mapping lives in :mod:`gk65.lighting_protocol`.  The OEM
    ignores the result of this command and the firmware has no lighting
    read-back, so success cannot be verified from the host.

    ``A5 01`` is deliberately **not** sent: the OEM function that sends it
    logs ``CDevKB::ToBootloader``, so it is a bootloader-related command.

    SAFETY: requires ``GK65_ALLOW_HARDWARE_WRITE=1``.
    """
    if not reports._hardware_write_enabled():
        raise RuntimeError(
            "Refusing to write lighting to real hardware: "
            "Set GK65_ALLOW_HARDWARE_WRITE=1 only for explicitly approved, supervised experiments."
        )
    from ..lighting_protocol import build_color_grid_packets, build_led_parameters
    from ..model.lighting import LightingState

    state = LightingState.from_dict(lighting)
    if state.effect == 21:
        # The OEM only sends the per-key colour grid in Custom mode.
        # The grid is sent in full (unpainted keys black) so removals
        # and clears overwrite colours left by earlier writes.
        packets = build_color_grid_packets(state)
    else:
        packets = [build_led_parameters(state)]
    for packet in packets:
        reports.write_raw(fd, REPORT_ID_CONFIG, packet)
