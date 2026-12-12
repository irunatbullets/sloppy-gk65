import os
import glob
import fcntl
import select
from pathlib import Path
from typing import Any, Mapping

from .macro_protocol import VK_TO_HID, encode_macro
from .model.keymap import FUNCTION_MACRO_TYPES

VID = 0x3532
PID = 0xC0C2
REPORT_SIZE = 64
HIDIOCGRAWINFO = 0x80084803

# Protocol constants. Sources are marked; see docs/protocol.md.
# Static analysis of original/app/C0C2/OemDrv.exe (SetMatrix, SetMacro,
# MallocMacroID, commit helper) unless stated otherwise.
MATRIX_CMD = 0xA0
MATRIX_WRITE_SUBCMD = {"base": 0x04, "fn": 0x05}  # A0 02 <04|05> ...
MATRIX_QUERY = bytes([0xA0, 0x02, 0x00, 0x01])    # 3-byte response (observed)
MATRIX_COMMIT = bytes([0xA0, 0x02, 0x03])         # logged as "ResetMatrix"
MACRO_ALLOCATE_CMD = 0xA7
MACRO_UPLOAD_CMD = 0xA8   # SetMacro: A8 ... (previous code wrongly used 0xAE)
MACRO_SAVE_CMD = 0xAA     # macro storage reset before uploads: AA 00
MACRO_CLEAR_CMD = 0xAB    # unverified
MACRO_READ_CMD = 0xAC     # unverified; the OEM app has no read-back path
LIGHTING_CMD = 0xAE
REPORT_ID_CONFIG = 0x04  # vendor config interface report ID
REPORT_ID_MACRO = 0x04   # same interface; macro packets are sent on it too

#: Matrix payload geometry confirmed from the OEM parser (126 slots, 6-byte
#: function records) and SetMatrix (14 chunks of 54 bytes).
MATRIX_RECORDS = 126
MATRIX_RECORD_SIZE = 6
MATRIX_CHUNKS = 14
MATRIX_CHUNK_DATA = 54

# Backwards-compatible aliases.
MATRIX_READ_CMD = MATRIX_CMD

LAYER_TO_SUBCMD = {"base": 0x04, "fn": 0x05}
SUBCMD_TO_LAYER = {0x04: "base", 0x05: "fn"}


def get_device_info(fd):
    buf = bytearray(8)
    fcntl.ioctl(fd, HIDIOCGRAWINFO, buf, True)
    return {
        "bustype": int.from_bytes(buf[0:4], "little"),
        "vendor": int.from_bytes(buf[4:6], "little"),
        "product": int.from_bytes(buf[6:8], "little"),
    }


class HidTransport:
    """Stateful HID transport for the GK65 vendor config interface.

    The transport owns the open file descriptor. Callers use connect()/close()
    and the read/write helpers. No device is opened at construction time.
    """

    def __init__(self, device_path: str | None = None, *, vendor_id: int = VID, product_id: int = PID):
        self.device_path = device_path
        self.vendor_id = vendor_id
        self.product_id = product_id
        self.fd: int | None = None
        self.selected_path: str | None = None

    @property
    def is_connected(self) -> bool:
        return self.fd is not None

    def connect(self) -> int:
        if self.fd is not None:
            return self.fd
        if self.device_path:
            fd = open_device_path(self.device_path, vendor_id=self.vendor_id, product_id=self.product_id)
            self.fd = fd
            self.selected_path = self.device_path
            return fd
        candidates = enumerate_devices(vendor_id=self.vendor_id, product_id=self.product_id)
        if not candidates:
            raise RuntimeError(
                f"GK65 device not found (VID {self.vendor_id:04X} PID {self.product_id:04X}). "
                "Check that the keyboard is connected and visible in /sys/class/hidraw."
            )
        ordered = sorted(
            candidates,
            key=lambda d: (not d["is_vendor_config_interface"], not d["has_report_id_04"], d["path"]),
        )
        errors = []
        for dev in ordered:
            path = dev["path"]
            try:
                fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
            except OSError as exc:
                hint = ""
                try:
                    st = os.stat(path)
                    hint = f" (mode={oct(st.st_mode & 0o777)}, uid={st.st_uid}, gid={st.st_gid})"
                except OSError:
                    pass
                errors.append(f"{path}: open failed: {exc}{hint}")
                continue
            try:
                info = get_device_info(fd)
            except OSError as exc:
                errors.append(f"{path}: ioctl HIDIOCGRAWINFO failed: {exc}")
                os.close(fd)
                continue
            if info["vendor"] != self.vendor_id or info["product"] != self.product_id:
                errors.append(f"{path}: ioctl VID/PID mismatch ({info['vendor']:04X}:{info['product']:04X})")
                os.close(fd)
                continue
            if not dev["has_report_id_04"]:
                errors.append(f"{path}: no report ID 0x04 in descriptor")
                os.close(fd)
                continue
            self.fd = fd
            self.selected_path = path
            return fd
        detail = "; ".join(errors) if errors else "no usable interface"
        seen = ", ".join(f"{d['path']}({'config' if d['is_vendor_config_interface'] else 'kbd'})" for d in ordered) or "none"
        raise RuntimeError(
            f"GK65 vendor config interface not found/openable (VID {self.vendor_id:04X} PID {self.product_id:04X}). "
            f"Candidates: {seen}. Errors: {detail}"
        )

    def close(self) -> None:
        if self.fd is not None:
            try:
                os.close(self.fd)
            finally:
                self.fd = None

    def read_reports(self, timeout_ms: int = 100):
        if self.fd is None:
            raise RuntimeError("transport not connected")
        return read_reports_blocking(self.fd, timeout_ms=timeout_ms)

    def drain(self, quiet_ms: int = 120):
        if self.fd is None:
            return []
        return drain_reports(self.fd, quiet_ms=quiet_ms)

    def write(self, report_id: int, data: bytes) -> None:
        if self.fd is None:
            raise RuntimeError("transport not connected")
        write_raw(self.fd, report_id, data)


def open_device_path(path: str, *, vendor_id: int = VID, product_id: int = PID) -> int:
    """Open an explicit hidraw path after validating it is the expected GK65."""
    fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    try:
        info = get_device_info(fd)
        if info["vendor"] != vendor_id or info["product"] != product_id:
            raise RuntimeError(
                f"{path} is not GK65 {vendor_id:04X}:{product_id:04X} (got {info['vendor']:04X}:{info['product']:04X})"
            )
        return fd
    except Exception:
        os.close(fd)
        raise


def _parse_uevent(path: Path) -> dict[str, str]:
    info: dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                info[k.strip()] = v.strip()
    except OSError:
        pass
    return info


def _hid_id_from_uevent(uevent: dict[str, str]) -> tuple[int, int] | None:
    # HID_ID format: 0003:00003532:0000C0C2 (bus:vid:pid)
    hid_id = uevent.get("HID_ID")
    if not hid_id:
        return None
    parts = hid_id.split(":")
    if len(parts) != 3:
        return None
    try:
        return int(parts[1], 16), int(parts[2], 16)
    except ValueError:
        return None


def enumerate_devices(*, vendor_id: int = VID, product_id: int = PID) -> list[dict[str, Any]]:
    """Enumerate matching GK65 HID interfaces.

    Returns dicts with path, vendor/product, report descriptor evidence, and
    whether the interface looks like the vendor config interface (report ID 0x04
    + vendor usage page 0xFF00 + 63-byte reports).
    """
    devices: list[dict[str, Any]] = []
    for hidraw in sorted(glob.glob("/dev/hidraw*")):
        name = os.path.basename(hidraw)
        sys = Path(f"/sys/class/hidraw/{name}/device")
        uevent = _parse_uevent(sys / "uevent")
        ids = _hid_id_from_uevent(uevent)
        if ids is None:
            continue
        vid, pid = ids
        if vid != vendor_id or pid != product_id:
            continue
        desc_path = sys / "report_descriptor"
        try:
            desc = desc_path.read_bytes()
        except OSError:
            desc = b""
        has_report_04 = b"\x85\x04" in desc
        has_vendor_page = b"\x06\x00\xff" in desc or b"\x06\x00\xFF" in desc
        # 0x95 0x3f = 63 report count (common for this device)
        has_63 = b"\x95\x3f" in desc.lower() or b"\x95\x3f" in desc
        devices.append({
            "path": hidraw,
            "name": name,
            "vendor_id": vid,
            "product_id": pid,
            "hid_name": uevent.get("HID_NAME", ""),
            "hid_phys": uevent.get("HID_PHYS", ""),
            "hid_uniq": uevent.get("HID_UNIQ", ""),
            "report_descriptor_len": len(desc),
            "has_report_id_04": has_report_04,
            "has_vendor_page": has_vendor_page,
            "has_63_byte_reports": has_63,
            "is_vendor_config_interface": has_report_04 and has_vendor_page,
        })
    return devices


def gk65_config_permission_problem() -> str | None:
    """Return the config node's path if present but not openable, else None.

    Used for first-run guidance: the GK65 is plugged in (found via sysfs,
    so this works whatever hidraw number it currently has) but Linux
    permissions block opening it - typically the one-time udev rule
    from the README has not been installed on this machine yet.
    """
    for device in enumerate_devices():
        if device["is_vendor_config_interface"]:
            if not os.access(device["path"], os.R_OK | os.W_OK):
                return device["path"]
            return None
    return None


UDEV_RULE_FILENAME = "70-gk65-hid.rules"
UDEV_RULE_CONTENT = (
    'KERNEL=="hidraw*", SUBSYSTEM=="hidraw", '
    'ATTRS{idVendor}=="3532", ATTRS{idProduct}=="c0c2", '
    'MODE="0666", TAG+="uaccess"\n'
)
UDEV_SETUP_COMMAND = (
    "sudo tee /etc/udev/rules.d/70-gk65-hid.rules <<'EOF'\n"
    + UDEV_RULE_CONTENT
    + "EOF\n"
    "sudo udevadm control --reload-rules && "
    "sudo udevadm trigger --subsystem-match=hidraw"
)


def find_device(*, vendor_id: int = VID, product_id: int = PID) -> int:
    """Open the GK65 vendor config HID interface and return an fd.

    Selection is by VID/PID + report descriptor evidence (report ID 0x04 on a
    vendor usage page). The actual /dev/hidraw node name is not hardcoded.
    """
    candidates = enumerate_devices(vendor_id=vendor_id, product_id=product_id)
    if not candidates:
        raise RuntimeError(
            f"GK65 device not found (VID {vendor_id:04X} PID {product_id:04X}). "
            "Check that the keyboard is connected and visible in /sys/class/hidraw."
        )

    # Prefer the vendor config interface.
    ordered = sorted(
        candidates,
        key=lambda d: (
            not d["is_vendor_config_interface"],
            not d["has_report_id_04"],
            d["path"],
        ),
    )

    errors: list[str] = []
    for dev in ordered:
        path = dev["path"]
        try:
            fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        except OSError as exc:
            # Add actionable diagnostics.
            hint = ""
            try:
                st = os.stat(path)
                hint = f" (mode={oct(st.st_mode & 0o777)}, uid={st.st_uid}, gid={st.st_gid})"
            except OSError:
                pass
            errors.append(f"{path}: open failed: {exc}{hint}")
            continue
        try:
            info = get_device_info(fd)
        except OSError as exc:
            errors.append(f"{path}: ioctl HIDIOCGRAWINFO failed: {exc}")
            os.close(fd)
            continue
        if info["vendor"] != vendor_id or info["product"] != product_id:
            errors.append(
                f"{path}: ioctl VID/PID mismatch ({info['vendor']:04X}:{info['product']:04X})"
            )
            os.close(fd)
            continue
        # Require report ID 0x04 for config transport.
        if not dev["has_report_id_04"]:
            errors.append(f"{path}: no report ID 0x04 in descriptor")
            os.close(fd)
            continue
        # Success.
        return fd

    detail = "; ".join(errors) if errors else "no usable interface"
    seen = ", ".join(
        f"{d['path']}({'config' if d['is_vendor_config_interface'] else 'kbd'})" for d in ordered
    ) or "none"
    raise RuntimeError(
        f"GK65 vendor config interface not found/openable (VID {vendor_id:04X} PID {product_id:04X}). "
        f"Candidates: {seen}. Errors: {detail}"
    )


def read_reports_blocking(fd, timeout_ms: int = 100) -> bytes | None:
    """Read a single HID input report with timeout."""
    readable, _, _ = select.select([fd], [], [], timeout_ms / 1000.0)
    if not readable:
        return None
    try:
        report = os.read(fd, REPORT_SIZE)
        return report or None
    except BlockingIOError:
        return None
    except OSError:
        return None


def drain_reports(fd, quiet_ms: int = 120) -> list[bytes]:
    """Read until no report arrives for quiet_ms."""
    reports: list[bytes] = []
    while True:
        report = read_reports_blocking(fd, timeout_ms=quiet_ms)
        if report is None:
            break
        reports.append(report)
    return reports


def write_raw(fd, report_id: int, data: bytes) -> None:
    """Write a raw HID report to the device."""
    if len(data) > REPORT_SIZE - 1:
        raise ValueError(f"Report data too large: {len(data)} bytes")
    payload = bytes(data).ljust(REPORT_SIZE - 1, b"\x00")
    report = bytes([report_id]) + payload
    os.write(fd, report)


def make_matrix_query(layer: str = "base") -> bytes:
    """Build the read-only matrix query confirmed in OemDrv.exe fcn.00437e70.

    The device answers with a short status/matrix report, not a keymap dump.
    """
    return MATRIX_QUERY


def make_matrix_query_generic() -> bytes:
    return bytes([MATRIX_READ_CMD, 0x02, 0x00, 0x01])


_HID_TO_VK = {usage: vk for vk, usage in VK_TO_HID.items()}
# _MASK_TO_VK is built next to MODIFIER_VK_TO_MASK below.


def _decode_lwkb_record(rec: bytes) -> dict[str, int] | None:
    """Decode one LWKB record, or return None if it is not an LWKB shape."""
    if len(rec) != 6:
        return None
    hw = int.from_bytes(rec[1:5], "little")
    if hw == 0:
        return {"type": 0x02, "code": 0x00, "flags": 0} if rec[0] else None
    if hw == 0xFF:
        return {"type": 0x02, "code": VK_FN_PSEUDO, "flags": 0}
    if hw == 0xFE:
        return {"type": 0x02, "code": 0xFB, "flags": 0}
    low = hw & 0xFF
    if low == 0xFC:
        mask, usage, second = (hw >> 8) & 0xFF, (hw >> 16) & 0xFF, (hw >> 24) & 0xFF
        if mask and not usage and not second and mask in _MASK_TO_VK:
            return {"type": 0x02, "code": _MASK_TO_VK[mask], "flags": 0}
        code = _HID_TO_VK.get(usage, usage)
        return {"type": 0x02, "code": code, "flags": mask}
    for code, value in MEDIA_HARDWARE_CODES.items():
        if hw == value:
            return {"type": 0x04, "code": code, "flags": 0}
    for code, value in HARDWARE_FUNCTION_CODES.items():
        if hw == value:
            return {"type": 0x08, "code": code, "flags": 0}
    if low in FUNCTION_MACRO_TYPES:
        # For variant 0xF3 the top byte is the cycle count (see
        # build_matrix_record); for the other variants flags is the
        # third byte, which the OEM always sends as 0.
        flags = (
            (hw >> 24) & 0xFF if low == 0xF3 else (hw >> 16) & 0xFF
        )
        return {"type": low, "code": (hw >> 8) & 0xFF, "flags": flags}
    return None


def parse_matrix_payload(payload: bytes) -> dict[int, dict[str, int] | int]:
    """Parse a matrix payload into an index->function mapping.

    LWKB records (the format this app sends) are decoded first.  Payloads
    that do not look like LWKB fall back to the legacy heuristic:
    6-byte ``(type, code, flags, 0, 0, 0)`` records, then 3-byte records.
    Returns dict keyed by slot position in the record list.
    """
    data = bytes(payload)
    if len(data) >= 6:
        lwkb: dict[int, dict[str, int] | int] = {}
        decoded = 0
        for i in range(min(len(data) // 6, MATRIX_RECORDS)):
            rec = data[i * 6:(i + 1) * 6]
            if rec == bytes(6):
                continue
            value = _decode_lwkb_record(rec)
            if value is not None:
                lwkb[i] = value
                decoded += 1
        if decoded:
            return lwkb
    data = bytes(payload)
    # strip trailing zero padding for heuristic, but keep minimum
    # Try 6-byte records first when length is divisible/reasonable.
    records: dict[int, dict[str, int] | int] = {}
    if len(data) >= 6:
        # Heuristic: if bytes at positions 3..5 are mostly zero, treat as 6-byte records.
        six_like = 0
        total = min(len(data) // 6, 126)
        for i in range(total):
            rec = data[i*6:(i+1)*6]
            if len(rec) == 6 and rec[3:6] == b"\x00\x00\x00":
                six_like += 1
        if total > 0 and six_like >= max(1, total // 2):
            for i in range(total):
                rec = data[i*6:(i+1)*6]
                if len(rec) < 6:
                    break
                t, code, flags = rec[0], rec[1], rec[2]
                if t == 0 and code == 0 and flags == 0:
                    # Could be empty slot; keep as standard 0
                    records[i] = {"type": 0x02, "code": 0x00, "flags": 0}
                else:
                    records[i] = {"type": t, "code": code, "flags": flags}
            return records
    # Fallback: 3-byte records
    total3 = min(len(data) // 3, 126)
    for i in range(total3):
        rec = data[i*3:(i+1)*3]
        if len(rec) < 3:
            break
        t, code, flags = rec[0], rec[1], rec[2]
        records[i] = {"type": t, "code": code, "flags": flags}
    return records


def _hardware_write_enabled() -> bool:
    # Safety guard: real hardware writes are only allowed when explicitly enabled.
    # This prevents accidental/speculative writes while protocol is still being confirmed.
    return os.environ.get("GK65_ALLOW_HARDWARE_WRITE", "").strip() == "1"


def probe_device(fd) -> dict[str, Any]:
    """Passively probe the device and record safe read-only evidence.

    This does NOT write config-changing commands. It drains pending reports and
    issues the documented read-only matrix query (A0 02 00 01), recording the
    raw response. The response observed on GK65 C0C2 is an ack/status packet,
    not a full keymap dump; callers must not treat it as keymap data.
    """
    evidence: dict[str, Any] = {
        "vid": VID,
        "pid": PID,
        "passive_reports": [],
        "matrix_query_reports": [],
        "notes": [],
    }
    drained = drain_reports(fd, quiet_ms=120)
    evidence["passive_reports"] = [r.hex(" ") for r in drained[:10]]

    # Documented candidate read-only query.
    drain_reports(fd, quiet_ms=30)
    write_raw(fd, REPORT_ID_CONFIG, make_matrix_query_generic())
    reports = []
    for _ in range(20):
        r = read_reports_blocking(fd, timeout_ms=100)
        if r is None:
            if reports:
                break
            continue
        reports.append(r)
        if len(reports) >= 10:
            break
    evidence["matrix_query_reports"] = [r.hex(" ") for r in reports[:10]]
    if not reports:
        evidence["notes"].append("No response to A0 02 00 01 query.")
    else:
        evidence["notes"].append(
            "Received response to A0 02 00 01; on tested hardware this was an ack/status packet, not full keymap data."
        )
    return evidence


def read_keymap(fd, layer: str = "base") -> dict[int, Any]:
    """Read keymap from the keyboard.

    IMPORTANT: The full keymap read protocol is not confirmed on real hardware.
    The documented A0 02 00 01 query returns an ack/status packet on the tested
    GK65 (C0C2) but does not return matrix data. This function therefore refuses
    to guess. It raises RuntimeError with captured evidence.
    """
    evidence = probe_device(fd)
    raise RuntimeError(
        "Real keymap read is not confirmed for this GK65 firmware. "
        "Refusing to fabricate keymap data. "
        f"Probe evidence: passive={len(evidence['passive_reports'])} report(s), "
        f"matrix_query={evidence['matrix_query_reports'][:2]}"
    )


# ---------------------------------------------------------------------------
# CDevLWKB record encoding
#
# Decoded 2026-12-12 from OemDrv.exe (C0C2) ``keyinfo_to_hardware_code``
# at 0x43a6a0, the base builder at 0x43bac0 and the Fn builder at 0x43bb80,
# and confirmed byte-for-byte against the 2026-12-11 USBPcap captures of a
# real OEM Apply.  Each 6-byte record is:
#
#     <matrix index> <32-bit hardware code, little-endian> <0x00>
#
# The hardware code is *not* the CDevKB ``<usage> <type> <flags>`` triple
# this module used until 2026-12-12 (that grafted the CDevKB record layout
# onto the LWKB packet framing and was the reason custom remaps were
# acknowledged but did not reliably take effect).
# ---------------------------------------------------------------------------

#: Hardware codes (u32) for sloppy65 media functions (Cfg.ini type 0x04),
#: from the jump table at 0x43ab3c in ``keyinfo_to_hardware_code`` (OEM
#: internal types 3/4, keyed by the Cfg.ini media code).
MEDIA_HARDWARE_CODES: dict[int, int] = {
    0x21: 0xA0,
    0x22: 0x93,
    0x23: 0x94,
    0x24: 0x95,
    0x25: 0x96,
    0x26: 0x90,
    0x27: 0x91,
    0x28: 0x92,
    0x30: 0xA2,
    0x31: 0xA4,
    0x32: 0xA1,
    0x33: 0xA5,
    0x34: 0xA3,
    0x35: 0xA6,
    0x36: 0xA7,
    0x37: 0xA8,
    0x38: 0xA9,
    0x39: 0xAA,
}

#: Hardware codes (u32) for sloppy65 hardware functions (Cfg.ini type 0x08),
#: from the indexed table at 0x43aa64/0x43aa98 (OEM internal type 8, keyed
#: by the Cfg.ini hardware code).
HARDWARE_FUNCTION_CODES: dict[int, int] = {
    0x01: 0x09FB,
    0x02: 0x0EFB,
    0x04: 0x07FB,
    0x05: 0x08FB,
    0x06: 0x04FB,
    0x07: 0x05FB,
    0x08: 0x00FB,
    0x09: 0x01FB,
    0x0A: 0x02FB,
    0x0B: 0x0DFB,
    0x0C: 0x10FB,
    0xA2: 0x00BF,
}

#: Modifier VK codes encoded as a modifier bitmask in hardware-code byte 1
#: (record byte 2), matching the OEM factory matrix: LCtrl fc 01, LShift
#: fc 02, LAlt fc 04, RCtrl fc 10, RShift fc 20, RAlt fc 40.  Generic
#: modifiers map to their left-hand equivalent, as in ``VK_TO_HID``.
MODIFIER_VK_TO_MASK: dict[int, int] = {
    0xA2: 0x01,  # VK_LCONTROL
    0x11: 0x01,  # VK_CONTROL (generic -> left)
    0xA0: 0x02,  # VK_LSHIFT
    0x10: 0x02,  # VK_SHIFT (generic -> left)
    0xA4: 0x04,  # VK_LMENU
    0x12: 0x04,  # VK_MENU (generic -> left)
    0xA3: 0x10,  # VK_RCONTROL
    0xA1: 0x20,  # VK_RSHIFT
    0xA5: 0x40,  # VK_RMENU
}

VK_FN_PSEUDO = 0xFA  # pseudo-VK for the Fn key in the OEM internal model

_MASK_TO_VK = {mask: vk for vk, mask in MODIFIER_VK_TO_MASK.items()}


def hardware_code(function_type: int, code: int, flags: int = 0) -> int:
    """Return the 32-bit LWKB hardware code for one key function.

    ``function_type``/``code``/``flags`` use the sloppy65 model numbering
    (Cfg.ini types 0x02 standard VK, 0x04 media, 0x08 hardware), *not* the
    OEM internal entry types.  Raises ``ValueError`` for functions whose
    LWKB encoding is unknown, rather than emitting a guessed record.
    """
    t = int(function_type) & 0xFF
    code = int(code) & 0xFF
    flags = int(flags) & 0xFF
    if t == 0x02:  # standard virtual key
        if flags:
            raise ValueError(
                "standard key combinations (non-zero flags) have no "
                "confirmed LWKB encoding in this app's model"
            )
        if code == VK_FN_PSEUDO:
            return 0xFF  # OEM: Fn key record is 73 ff 00 00 00 00
        if code == 0xFB:
            return 0xFE  # OEM pseudo-key 0xFB at 0x43a78e (not in catalog)
        if code in MODIFIER_VK_TO_MASK:
            return 0xFC | (MODIFIER_VK_TO_MASK[code] << 8)
        if code == 0x5B:  # VK_LWIN: OEM encodes it as a plain usage 0xE3
            return 0xFC | (0xE3 << 16)
        if code == 0x5C:  # VK_RWIN: by symmetry with LWin (unproven)
            return 0xFC | (0xE7 << 16)
        usage = VK_TO_HID.get(code)
        if usage is None:
            raise ValueError(
                f"no HID usage known for virtual key 0x{code:02X}; "
                "refusing to guess an LWKB record"
            )
        return 0xFC | (usage << 16)
    if t == 0x04:  # media
        if flags:
            raise ValueError("media functions with non-zero flags are unsupported")
        try:
            return MEDIA_HARDWARE_CODES[code]
        except KeyError:
            raise ValueError(
                f"media code 0x{code:02X} has no LWKB hardware code"
            ) from None
    if t == 0x08:  # keyboard hardware function
        if flags:
            raise ValueError(
                "hardware functions with non-zero flags are unsupported"
            )
        try:
            return HARDWARE_FUNCTION_CODES[code]
        except KeyError:
            raise ValueError(
                f"hardware function 0x{code:02X} has no LWKB hardware code"
            ) from None
    raise ValueError(f"unsupported key function type 0x{t:02X}")


def _assignment_parts(value: Any) -> tuple[int, int, int]:
    if isinstance(value, Mapping):
        parts = (
            int(value.get("type", 0x02)),
            int(value.get("code", 0)),
            int(value.get("flags", 0)),
        )
    else:
        parts = (0x02, int(value), 0)
    if isinstance(value, bool) or any(not 0 <= part <= 0xFF for part in parts):
        raise ValueError(f"key function values out of byte range: {value!r}")
    return parts


def build_matrix_record(index: int, value: Any) -> bytes:
    """Build one 6-byte LWKB record ``<idx> <hardware code LE> 00``."""
    i = int(index)
    t, code, flags = _assignment_parts(value)
    if t in FUNCTION_MACRO_TYPES:
        if t == 0xF3:
            # OEM "specific cycle times" variant: the top byte of the
            # hardware code is the cycle count.  Confirmed by the
            # 2026-12-12 USBPcap capture of an OEM macro-bind Apply
            # (specific times = 1, bound to P/matrix 0x34), whose
            # record is ``34 f3 01 00 01 00``.  Our Play-once bindings
            # carry flags=0, which means a count of 1 here; sending 0
            # ("cycle zero times") was why Play once never played.
            count = flags or 1
            hw = t | (code << 8) | (count << 24)
        else:
            if flags:
                raise ValueError("macro records with non-zero flags are unsupported")
            hw = t | (code << 8)
    else:
        hw = hardware_code(t, code, flags)
    return bytes([i]) + hw.to_bytes(4, "little") + b"\x00"


def build_matrix_payload(assignments: Mapping[int, Any] | None = None) -> bytes:
    """Build the 756-byte base-layer matrix payload (126 six-byte records).

    Slots without an assignment stay all-zero, matching the OEM base
    builder (0x43bac0), which skips entries with no matrix index or with
    an unconvertible function.  A ``None`` assignment (disabled key) also
    leaves the slot all-zero.
    """
    matrix = bytearray(MATRIX_RECORDS * MATRIX_RECORD_SIZE)
    for idx, value in (assignments or {}).items():
        i = int(idx)
        if not 0 <= i < MATRIX_RECORDS or value is None:
            continue
        off = i * MATRIX_RECORD_SIZE
        matrix[off:off + MATRIX_RECORD_SIZE] = build_matrix_record(i, value)
    return bytes(matrix)


def build_fn_matrix_payload(
    assignments: Mapping[int, Any] | None = None,
    physical_indices: Any = (),
) -> bytes:
    """Build the sparse 756-byte Fn-layer payload the OEM sends.

    Matching the OEM Fn builder (0x43bb80): every physical key slot gets
    an ``<idx> 00 00 00 00 00`` placeholder (meaning "firmware default Fn
    function"), and only keys with a custom Fn assignment carry a real
    hardware-code record.  Non-physical slots stay all-zero.
    """
    matrix = bytearray(MATRIX_RECORDS * MATRIX_RECORD_SIZE)
    for idx in physical_indices or ():
        i = int(idx)
        if 0 <= i < MATRIX_RECORDS:
            matrix[i * MATRIX_RECORD_SIZE] = i
    for idx, value in (assignments or {}).items():
        i = int(idx)
        if not 0 <= i < MATRIX_RECORDS or value is None:
            continue
        off = i * MATRIX_RECORD_SIZE
        matrix[off:off + MATRIX_RECORD_SIZE] = build_matrix_record(i, value)
    return bytes(matrix)


def build_layer_payload(
    layer: str,
    assignments: Mapping[int, Any] | None = None,
    physical_indices: Any = None,
) -> bytes:
    """Dispatch to the base or sparse-Fn payload builder."""
    if layer == "fn":
        return build_fn_matrix_payload(assignments, physical_indices or ())
    if layer == "base":
        return build_matrix_payload(assignments)
    raise ValueError(f"Unknown layer: {layer}")


def build_matrix_chunk_packet(subcmd: int, chunk_num: int, chunk: bytes) -> bytes:
    """Build one 63-byte SetMatrix report payload.

    Verified on hardware (2026-12-09) for both layers::

        A0 02 04 <chunk 1..14> 0E <layer> <54 data bytes> A5 00 00

    ``layer`` is ``1`` for the base layer and ``2`` for Fn.  This is the
    ``CDevLWKB`` dialect in ``OemDrv.exe``.  The ``CDevKB`` dialect
    (``A0 02 <04|05> ...``) is acknowledged by the device but never applied.
    """
    if not 1 <= chunk_num <= MATRIX_CHUNKS:
        raise ValueError(f"chunk number out of range: {chunk_num}")
    if len(chunk) > MATRIX_CHUNK_DATA:
        raise ValueError(f"chunk too large: {len(chunk)} > {MATRIX_CHUNK_DATA}")
    layer = 2 if subcmd == 0x05 else 1
    packet = (
        bytes([MATRIX_CMD, 0x02, 0x04, chunk_num, 0x0E, layer])
        + bytes(chunk)
        + b"\xA5"
    )
    return packet.ljust(REPORT_SIZE - 1, b"\x00")


def reset_matrix(fd, timeout_ms: int = 1000) -> bytes:
    """Send ``A0 02 03`` (ResetMatrix) and wait for its acknowledgement.

    Observed behaviour (2026-12-09 tests, 2026-12-11 OEM USB capture):
    this restores the firmware's factory matrix.  It is **not** a commit
    step for custom writes — the OEM's normal Apply never sends it, and a
    custom Fn remap followed by ResetMatrix returned to factory Fn
    behaviour.  Do not send it after custom writes.

    SAFETY: requires ``GK65_ALLOW_HARDWARE_WRITE=1``.
    """
    if not _hardware_write_enabled():
        raise RuntimeError(
            "Refusing to send ResetMatrix to real hardware: "
            "set GK65_ALLOW_HARDWARE_WRITE=1 for explicitly approved operations."
        )
    write_raw(fd, REPORT_ID_CONFIG, MATRIX_COMMIT)
    ack = read_reports_blocking(fd, timeout_ms=timeout_ms)
    if ack is None:
        raise RuntimeError("GK65 did not acknowledge ResetMatrix")
    return ack


def write_keymap(
    fd,
    layer: str | int,
    assignments: Mapping[int, Any],
    physical_indices: Any = None,
) -> list[bytes]:
    """Write one keymap layer using the OEM SetMatrix sequence.

    Returns the acknowledgement report for each of the 14 chunks. The GK65
    has no configuration read-back, so these acknowledgements are the only
    evidence the device accepted the data.

    The base layer takes the full assignment table.  The Fn layer takes
    only the custom Fn assignments (sparse); pass ``physical_indices``
    (every physical key's matrix index) so untouched keys are sent as
    ``<idx> 00...`` placeholders, exactly as the OEM Fn builder emits.
    No ``ResetMatrix`` is sent: the OEM Apply never sends it, and it
    restores the factory matrix rather than committing custom writes.

    SAFETY: disabled by default. Requires ``GK65_ALLOW_HARDWARE_WRITE=1`` and
    an explicit approval for supervised hardware experiments. Every one of the
    14 chunks must be acknowledged by the device.
    """
    if not _hardware_write_enabled():
        raise RuntimeError(
            "Refusing to write keymap to real hardware: protocol not verified on this device. "
            "Set GK65_ALLOW_HARDWARE_WRITE=1 only for explicitly approved, supervised experiments."
        )
    if isinstance(layer, str):
        subcmd = LAYER_TO_SUBCMD.get(layer)
        if subcmd is None:
            raise ValueError(f"Unknown layer: {layer}")
    else:
        subcmd = int(layer)

    layer_name = "fn" if subcmd == 0x05 else "base"
    payload = build_layer_payload(layer_name, assignments, physical_indices)
    chunks = [
        payload[i:i + MATRIX_CHUNK_DATA]
        for i in range(0, len(payload), MATRIX_CHUNK_DATA)
    ]
    acks: list[bytes] = []
    for chunk_num, chunk in enumerate(chunks, start=1):
        packet = build_matrix_chunk_packet(subcmd, chunk_num, chunk)
        write_raw(fd, REPORT_ID_CONFIG, packet)
        ack = _read_echo_ack(fd, bytes([REPORT_ID_CONFIG]) + packet)
        if ack is None:
            raise RuntimeError(
                f"GK65 did not acknowledge matrix chunk {chunk_num}/{len(chunks)}"
            )
        acks.append(ack)
    return acks


def _read_echo_ack(fd, expected: bytes, timeout_ms: int = 500) -> bytes | None:
    """Wait for the device's echo of the packet just sent.

    The GK65 echoes every vendor-interface write back verbatim (seen in
    the 2026-12-11 USBPcap capture), so acceptance means an exact echo.
    Unrelated reports arriving meanwhile are ignored until the deadline,
    instead of counting as this chunk's acknowledgement.
    """
    import time

    deadline = time.monotonic() + timeout_ms / 1000.0
    while True:
        remaining_ms = int((deadline - time.monotonic()) * 1000)
        if remaining_ms <= 0:
            return None
        report = read_reports_blocking(fd, timeout_ms=remaining_ms)
        if report is None:
            return None
        if report == expected:
            return report


def read_macros(fd) -> list[dict[str, Any]]:
    """Read macros from the device.

    Not supported: the OEM application has no macro read-back path and no
    read command is confirmed for this firmware. Returning an empty list
    would falsely look like "no macros", so this raises instead.
    """
    raise RuntimeError(
        "Reading macros from the GK65 is not supported: no read-back command "
        "is confirmed for this firmware. Macros are kept in local layouts."
    )


def allocate_macro(fd, macro_id: int = 0, size: int = 0) -> int:
    """Allocate macro storage: ``A7 <id> <len_hi> <len_lo>``.

    Packet layout confirmed from OemDrv.exe fcn.004381c0 (``len = size + 5``).
    The device must acknowledge the request; silence is treated as failure.
    The response status semantics are not fully confirmed.

    SAFETY: requires ``GK65_ALLOW_HARDWARE_WRITE=1``.
    """
    if not _hardware_write_enabled():
        raise RuntimeError(
            "Hardware operations require GK65_ALLOW_HARDWARE_WRITE=1 environment variable."
        )
    length = (int(size) + 5) & 0xFFFF
    payload = bytes([
        MACRO_ALLOCATE_CMD,
        macro_id & 0xFF,
        (length >> 8) & 0xFF,
        length & 0xFF,
    ])
    write_raw(fd, REPORT_ID_MACRO, payload)
    if read_reports_blocking(fd, timeout_ms=500) is None:
        raise RuntimeError("GK65 did not acknowledge macro allocation")
    return macro_id & 0xFF


def save_macro(fd, macro_id: int) -> bool:
    """Send ``AA 00``, the macro-storage reset used before uploads.

    ``OemDrv.exe`` fcn.00438260 sends ``AA 00``; its only caller is the macro
    branch of ``ApplySetting`` and a failure is logged as
    ``FreeMacroID(0) failed``, so it is treated as a storage reset rather than
    a commit.  The packet does not carry the macro id; the parameter is kept
    for API compatibility.  Returns True only when the device acknowledges
    the request.

    SAFETY: requires ``GK65_ALLOW_HARDWARE_WRITE=1``.
    """
    if not _hardware_write_enabled():
        raise RuntimeError(
            "Hardware operations require GK65_ALLOW_HARDWARE_WRITE=1 environment variable."
        )
    write_raw(fd, REPORT_ID_MACRO, bytes([MACRO_SAVE_CMD, 0x00]))
    return read_reports_blocking(fd, timeout_ms=500) is not None


def clear_macro(fd, macro_id: int) -> bool:
    """Clear a macro slot.

    Not supported: command ``0xAB`` is unverified for this firmware and does
    not appear in the analysed OEM code paths. Refusing is safer than sending
    an unknown command to the keyboard.
    """
    raise RuntimeError(
        "Clearing macros on the GK65 is not supported: no verified clear "
        "command exists for this firmware."
    )


def upload_macro(fd, macro_id: int, data: bytes) -> None:
    """Upload raw macro bytes in chunks of at most 57 bytes.

    Packet layout confirmed from OemDrv.exe fcn.00438030::

        A8 <id> 00 <chunk 1..N> <total chunks> <chunk length> <data...>

    The encoding of ``data`` (macro steps) is not understood yet; callers must
    supply already-encoded bytes. Each chunk must be acknowledged.

    SAFETY: requires ``GK65_ALLOW_HARDWARE_WRITE=1``.
    """
    if not _hardware_write_enabled():
        raise RuntimeError(
            "Hardware operations require GK65_ALLOW_HARDWARE_WRITE=1 environment variable."
        )
    data = bytes(data)
    total = max(1, (len(data) + 56) // 57)
    for n in range(total):
        chunk = data[n * 57:(n + 1) * 57]
        packet = bytes([
            MACRO_UPLOAD_CMD, macro_id & 0xFF, 0x00, n + 1, total, len(chunk),
        ]) + chunk
        write_raw(fd, REPORT_ID_MACRO, packet)
        if read_reports_blocking(fd, timeout_ms=500) is None:
            raise RuntimeError(f"GK65 did not acknowledge macro chunk {n + 1}/{total}")


def write_macros(fd, macros: list[dict[str, Any]]) -> None:
    """Upload the whole macro library using the OEM sequence.

    Decompiled from ``CDevKB::ApplySetting`` (``0x438920``) and ``SetMacro``
    (``0x438030``):

    1. ``AA 00`` is sent once before any macro data.  The OEM logs
       ``FreeMacroID(0) failed`` when it is not acknowledged, so it appears to
       reset the macro storage rather than commit it.  Its exact effect is
       unconfirmed.
    2. Macro ids start at 1 and are allocated with ``A7`` (length = payload + 5).
    3. Each payload is uploaded with ``A8`` in 57-byte chunks.

    The macro payload layout is decoded in :mod:`gk65.macro_protocol`.
    Binding a macro to a key (a matrix record referencing the macro id) is not
    implemented yet.

    SAFETY: requires ``GK65_ALLOW_HARDWARE_WRITE=1``.
    """
    if not _hardware_write_enabled():
        raise RuntimeError(
            "Hardware operations require GK65_ALLOW_HARDWARE_WRITE=1 environment variable."
        )
    if not macros:
        return
    encoded = [
        (macro_id, encode_macro(macro))
        for macro_id, macro in enumerate(macros, start=1)
    ]
    write_raw(fd, REPORT_ID_MACRO, bytes([MACRO_SAVE_CMD, 0x00]))
    if read_reports_blocking(fd, timeout_ms=500) is None:
        raise RuntimeError("GK65 did not acknowledge the macro storage reset")
    for macro_id, data in encoded:
        allocate_macro(fd, macro_id, len(data))
        upload_macro(fd, macro_id, data)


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
    if not _hardware_write_enabled():
        raise RuntimeError(
            "Refusing to write lighting to real hardware: "
            "Set GK65_ALLOW_HARDWARE_WRITE=1 only for explicitly approved, supervised experiments."
        )
    from .lighting_protocol import build_color_grid_packets, build_led_parameters
    from .model.lighting import LightingState

    state = LightingState.from_dict(lighting)
    if state.effect == 21:
        # The OEM only sends the per-key colour grid in Custom mode.
        # The grid is sent in full (unpainted keys black) so removals
        # and clears overwrite colours left by earlier writes.
        packets = build_color_grid_packets(state)
    else:
        packets = [build_led_parameters(state)]
    for packet in packets:
        write_raw(fd, REPORT_ID_CONFIG, packet)
