
import os
import fcntl
import select

DEVICE = "/dev/hidraw1"
REPORT_SIZE = 64


def get_device_info(fd):
    buf = bytearray(8)
    fcntl.ioctl(fd, 0x80084803, buf, True)

    return {
        "bus": int.from_bytes(buf[0:4], "little"),
        "vendor": int.from_bytes(buf[4:6], "little"),
        "product": int.from_bytes(buf[6:8], "little"),
    }


def open_device():
    fd = os.open(DEVICE, os.O_RDONLY | os.O_NONBLOCK)
    info = get_device_info(fd)

    if info["vendor"] != 0x3532 or info["product"] != 0xC0C2:
        os.close(fd)
        raise RuntimeError(f"Unexpected device: {info}")

    print(f"Opened GK65 vendor interface: {info}")
    return fd


def read_reports(fd):
    print("Listening for reports. Press Ctrl+C to stop.")

    try:
        while True:
            readable, _, _ = select.select([fd], [], [], 1.0)

            if not readable:
                continue

            try:
                report = os.read(fd, REPORT_SIZE)
            except BlockingIOError:
                continue

            if report:
                print(f"{len(report):02d} bytes: {report.hex(' ')}")

    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    fd = open_device()
    try:
        read_reports(fd)
    finally:
        os.close(fd)

