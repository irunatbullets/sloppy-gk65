"""GK65 HID report framing and safe, read-only command helpers.

Only framing and request construction live here.  Nothing in this module opens
a device or writes to hardware.  The command meanings below come from static
inspection of the original Windows utility; they are not a licence to send
undocumented or destructive commands to a physical keyboard.
"""

from __future__ import annotations

from dataclasses import dataclass

REPORT_ID = 0x04
REPORT_SIZE = 64
PAYLOAD_SIZE = REPORT_SIZE - 1

# Command bytes observed in the original utility / documented in protocol.md.
CMD_MATRIX = 0xA0
CMD_ALLOC_MACRO = 0xA7
CMD_MACRO_DATA = 0xA8
CMD_LED_PARAMS = 0xAE
CMD_ASK_TRIGGER = 0xB6
CMD_TRIGGER_RESPONSE = 0xB7


class ProtocolError(ValueError):
    """Raised when a report or response fails validation."""


def make_report(payload: bytes) -> bytes:
    """Wrap a command payload in a GK65 HID output report."""
    if len(payload) > PAYLOAD_SIZE:
        raise ValueError(f"Payload too large: {len(payload)} bytes")
    return bytes([REPORT_ID]) + payload.ljust(PAYLOAD_SIZE, b"\x00")


def parse_report(report: bytes) -> bytes:
    """Validate and extract a GK65 HID report payload."""
    if len(report) != REPORT_SIZE:
        raise ValueError(f"Expected 64 bytes, got {len(report)}")
    if report[0] != REPORT_ID:
        raise ValueError(f"Unexpected report ID: 0x{report[0]:02x}")
    return report[1:]


def make_trigger_request(enabled: bool = True) -> bytes:
    """Build a trigger-configuration request payload.

    Confirmed from the original utility: the request starts with ``B6 03``.
    The trailing enable byte is a preservation of the local working-tree
    hypothesis and has not been validated on hardware.
    """
    return bytes([
        CMD_ASK_TRIGGER,
        0x03,
        int(enabled),
    ])


def make_matrix_query() -> bytes:
    """Build the documented candidate read-only matrix query ``A0 02 00 01``.

    The original documentation marks this as untested on hardware.  This
    function is for tests and protocol tooling only; the application does not
    send it.
    """
    return bytes([CMD_MATRIX, 0x02, 0x00, 0x01])


@dataclass(frozen=True, slots=True)
class Response:
    """A decoded 64-byte input report."""

    command: int
    payload: bytes
    report: bytes

    @property
    def arguments(self) -> bytes:
        """Payload after the command byte, with report padding removed."""
        return self.payload[1:].rstrip(b"\x00")


def parse_response(report: bytes) -> Response:
    """Decode an input report without interpreting the command."""
    payload = parse_report(report)
    if not payload or payload[0] == 0:
        raise ProtocolError("empty response command")
    return Response(command=payload[0], payload=payload, report=report)


@dataclass(frozen=True, slots=True)
class TriggerState:
    """Decoded trigger response.

    The ``B7 03 <enabled>`` layout is a hypothesis based on the request shape;
    it has not been verified against captured hardware traffic.
    """

    enabled: bool
    raw: bytes


def parse_trigger_response(report: bytes) -> TriggerState:
    response = parse_response(report)
    if response.command != CMD_TRIGGER_RESPONSE:
        raise ProtocolError(
            f"Expected trigger response 0x{CMD_TRIGGER_RESPONSE:02X}, "
            f"got 0x{response.command:02X}"
        )
    if len(response.payload) < 3:
        raise ProtocolError("trigger response is too short")
    if response.payload[1] != 0x03:
        raise ProtocolError(
            f"Unexpected trigger sub-command: 0x{response.payload[1]:02X}"
        )
    return TriggerState(enabled=bool(response.payload[2]), raw=response.payload)
