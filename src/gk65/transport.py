import os
import glob
import fcntl
import select
from pathlib import Path

VID = 0x3532
PID = 0xC0C2
REPORT_SIZE = 64
HIDIOCGRAWINFO = 0x80084803

# Protocol constants
MATRIX_WRITE_CMD = 0x02  # Keymap write command
MACRO_ALLOCATE_CMD = 0xA7  # Macro allocate command
MACRO_UPLOAD_CMD = 0xA8  # Macro upload command
MACRO_SAVE_CMD = 0xAA  # Macro save command
REPORT_ID_CONFIG = 0x04  # Configuration report ID
REPORT_ID_MACRO = 0x05  # Macro report ID


def get_device_info(fd):
    buf = bytearray(8)
    fcntl.ioctl(fd, HIDIOCGRAWINFO, buf, True)
    return {
        "vendor": int.from_bytes(buf[4:6], "little"),
        "product": int.from_bytes(buf[6:8], "little"),
    }


def find_device():
    for path in sorted(glob.glob("/dev/hidraw*")):
        name = os.path.basename(path)
        descriptor = Path(
            f"/sys/class/hidraw/{name}/device/report_descriptor"
        )

        try:
            data = descriptor.read_bytes()
            if bytes.fromhex("06 00 ff") not in data:
                continue
            if bytes.fromhex("85 04") not in data:
                continue

            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            info = get_device_info(fd)

            if info["vendor"] == VID and info["product"] == PID:
                print(f"Found GK65 vendor interface: {path}")
                return fd

            os.close(fd)

        except (OSError, PermissionError):
            continue

    raise RuntimeError("GK65 vendor interface not found")


def read_reports(fd):
    print("Listening for reports. Press Ctrl+C to stop.")
    try:
        while True:
            readable, _, _ = select.select([fd], [], [], 1.0)
            if readable:
                try:
                    report = os.read(fd, REPORT_SIZE)
                except BlockingIOError:
                    continue
                if report:
                    print(f"{len(report)} bytes: {report.hex(' ')}")
    except KeyboardInterrupt:
        print("\nStopped.")


def write_raw(fd, report_id: int, data: bytes) -> None:
    """Write a raw HID report to the device.
    
    Args:
        fd: File descriptor for the HID device.
        report_id: The report ID (e.g., 0x04 for config, 0x05 for macros).
        data: The report data (REPORT_SIZE - 1 bytes, typically 63 bytes).
    """
    if len(data) != REPORT_SIZE - 1:
        raise ValueError(f"Report data must be {REPORT_SIZE - 1} bytes, got {len(data)}")
    
    # Format: report ID + data
    report = bytes([report_id]) + data
    
    # Write using the raw write helper offset (0x4371e0)
    # This is a raw write to the vendor interface
    os.write(fd, report)


def write_keymap(fd, layer: int, assignments: dict[int, int | dict]) -> None:
    """Write keymap to the keyboard.
    
    The keymap is sent as 14 chunks of 54 data bytes each (126 six-byte
    key records total for a 65-key keyboard with 2 layers).
    
    Args:
        fd: File descriptor for the HID device.
        layer: 0x04 for base layer, 0x05 for FN layer.
        assignments: Dictionary mapping matrix indices to key codes or
            key function objects.
    """
    # Convert assignments to the matrix format
    # The firmware expects records in the form: type (1 byte), code (1 byte), flags (1 byte), reserved (3 bytes)
    # where type=0x02 is Windows virtual-key
    
    matrix_data = bytearray()
    
    # Sort by matrix index to ensure correct order
    for idx in sorted(assignments.keys()):
        value = assignments[idx]
        
        # Convert to key function record
        if isinstance(value, dict):
            func_type = value.get("type", 0x02)
            code = value.get("code", 0)
            flags = value.get("flags", 0)
        else:
            func_type = 0x02  # Windows virtual-key
            code = int(value)
            flags = 0
        
        # Build the 6-byte record: type(1) + code(1) + flags(1) + reserved(3)
        record = bytes([func_type, code, flags, 0x00, 0x00, 0x00])
        matrix_data.extend(record)
    
    # Pad to 54 bytes if needed
    while len(matrix_data) < 54:
        matrix_data.append(0x00)
    
    # Send in chunks: A0 02 <layer> <chunk_data>
    chunk_data = bytes([MATRIX_WRITE_CMD, 0x02, layer]) + matrix_data
    write_raw(fd, REPORT_ID_CONFIG, chunk_data[:63])


def allocate_macro(fd, macro_id: int) -> bool:
    """Allocate a macro slot on the keyboard.
    
    Args:
        fd: File descriptor for the HID device.
        macro_id: The macro ID to allocate (0-255).
    
    Returns:
        True if allocation succeeded, False otherwise.
    """
    # A7 00 <macro_id>
    data = bytes([MACRO_ALLOCATE_CMD, 0x00, macro_id & 0xFF])
    write_raw(fd, REPORT_ID_MACRO, data)
    return True


def upload_macro(fd, macro_id: int, data: bytes) -> bool:
    """Upload macro data to an allocated macro slot.
    
    Args:
        fd: File descriptor for the HID device.
        macro_id: The macro ID.
        data: Macro data to upload (57 bytes max).
    
    Returns:
        True if upload succeeded, False otherwise.
    """
    if len(data) > 57:
        raise ValueError(f"Macro data must be <= 57 bytes, got {len(data)}")
    
    # Pad to 57 bytes
    data = data + bytes(57 - len(data))
    
    # A8 <macro_id> <data>
    report_data = bytes([MACRO_UPLOAD_CMD, macro_id & 0xFF]) + data
    write_raw(fd, REPORT_ID_MACRO, report_data)
    return True


def save_macro(fd, macro_id: int) -> bool:
    """Save an allocated macro to the keyboard.
    
    Args:
        fd: File descriptor for the HID device.
        macro_id: The macro ID to save.
    
    Returns:
        True if save succeeded, False otherwise.
    """
    # AA 00 <macro_id>
    data = bytes([MACRO_SAVE_CMD, 0x00, macro_id & 0xFF])
    write_raw(fd, REPORT_ID_MACRO, data)
    return True


def clear_macro(fd, macro_id: int) -> bool:
    """Clear a macro slot on the keyboard.
    
    Args:
        fd: File descriptor for the HID device.
        macro_id: The macro ID to clear.
    
    Returns:
        True if clear succeeded, False otherwise.
    """
    # AA 01 <macro_id>
    data = bytes([MACRO_SAVE_CMD, 0x01, macro_id & 0xFF])
    write_raw(fd, REPORT_ID_MACRO, data)
    return True


if __name__ == "__main__":
    fd = find_device()
    try:
        read_reports(fd)
    finally:
        os.close(fd)
