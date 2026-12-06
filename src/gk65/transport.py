import os
import glob
import fcntl
import select
from pathlib import Path

VID = 0x3532
PID = 0xC0C2
REPORT_SIZE = 64
HIDIOCGRAWINFO = 0x80084803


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


if __name__ == "__main__":
    fd = find_device()
    try:
        read_reports(fd)
    finally:
        os.close(fd)
