"""Hypothetical RGB command builders for the GK65.

.. warning::
   Everything in this module is **unverified**.  The byte layout is inferred
   from static inspection of the original Windows utility (``AE 01``, ``AE 07``,
   ``A5 01``, ``AA 00``) and from ``Cfg.ini`` values.  No captured hardware
   traffic was available, so these builders are for documentation, tests and a
   future opt-in hardware backend.  The application never sends them.

Confirmed from disassembly:

* ``AE 01`` is sent with four following bytes (probably mode/colour data).
* ``AE 07`` is sent with arguments.
* ``A5 01`` and ``AA 00`` are short commands (likely apply/save).
* Reports are 64 bytes with report ID ``0x04`` (see :mod:`gk65.protocol`).

Everything about the *meaning* of the argument bytes below is a hypothesis.
"""

from __future__ import annotations

from .model.lighting import LightingState
from .protocol import PAYLOAD_SIZE, make_report

CMD_LED_PARAMS = 0xAE
CMD_LED_APPLY = 0xA5
CMD_LED_SAVE = 0xAA
LED_SUB_PARAMS = 0x01
LED_SUB_OPTION = 0x07

CHUNK_SIZE = PAYLOAD_SIZE


class LightingProtocolError(ValueError):
    """Raised when a lighting command cannot be encoded."""


def build_led_parameters(
    state: LightingState, *, include_rgb: bool = True
) -> bytes:
    """Build the hypothesised ``AE 01`` parameter payload.

    Order: ``AE 01 enabled effect brightness red green blue``.  The original
    ``Cfg.ini`` value ``LEDParam=1,4,9,255,0,0`` is consistent with
    ``enabled, effect, brightness, red, green, blue`` but this has not been
    confirmed against the device.
    """
    if not isinstance(state, LightingState):
        raise LightingProtocolError("state must be a LightingState")
    payload = bytes(
        [
            CMD_LED_PARAMS,
            LED_SUB_PARAMS,
            int(state.enabled),
            state.effect,
            state.brightness,
        ]
    )
    if include_rgb:
        payload += bytes(state.color)
    return payload


def build_led_option(option: int, value: int) -> bytes:
    """Build the hypothesised ``AE 07`` option payload."""
    if not 0 <= option <= 0xFF or not 0 <= value <= 0xFF:
        raise LightingProtocolError("option and value must fit in one byte")
    return bytes([CMD_LED_PARAMS, LED_SUB_OPTION, option, value])


def build_led_apply() -> bytes:
    """Build the short ``A5 01`` command observed in the original utility."""
    return bytes([CMD_LED_APPLY, 0x01])


def build_led_save() -> bytes:
    """Build the short ``AA 00`` command observed in the original utility."""
    return bytes([CMD_LED_SAVE, 0x00])


def chunk_payload(payload: bytes, chunk_size: int = CHUNK_SIZE) -> list[bytes]:
    """Split a payload into report-sized chunks (as the utility does)."""
    if chunk_size <= 0:
        raise LightingProtocolError("chunk_size must be positive")
    return [
        payload[offset : offset + chunk_size]
        for offset in range(0, len(payload), chunk_size)
    ]


def make_led_reports(payload: bytes) -> list[bytes]:
    """Wrap each chunk of a lighting payload in a 64-byte HID report."""
    return [make_report(chunk) for chunk in chunk_payload(payload)]


def parse_led_ack(report: bytes) -> bytes:
    """Return the arguments of an ``AE``/``A5``/``AA`` acknowledgement.

    The exact acknowledgement semantics are unknown; this helper only checks
    the command byte and strips report padding.
    """
    from .protocol import parse_report

    payload = parse_report(report)
    if not payload or payload[0] not in {
        CMD_LED_PARAMS,
        CMD_LED_APPLY,
        CMD_LED_SAVE,
    }:
        raise LightingProtocolError("not a lighting acknowledgement")
    return payload[1:].rstrip(b"\x00")
