REPORT_ID = 0x04
REPORT_SIZE = 64
PAYLOAD_SIZE = REPORT_SIZE - 1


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

CMD_ASK_TRIGGER = 0xB6
CMD_TRIGGER_RESPONSE = 0xB7


def make_trigger_request() -> bytes:
    """Build the trigger-configuration request payload."""
    return bytes([CMD_ASK_TRIGGER, 0x03])
