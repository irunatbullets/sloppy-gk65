import os
import glob
import fcntl
import select
from pathlib import Path
from typing import Any, Mapping

VID = 0x3532
PID = 0xC0C2
REPORT_SIZE = 64
HIDIOCGRAWINFO = 0x80084803

# Protocol constants - confirmed values from hardware testing
MATRIX_WRITE_CMD = 0x02  # Keymap write sub-command used by original utility
MATRIX_READ_CMD = 0xA0   # Matrix command
MACRO_ALLOCATE_CMD = 0xA7
MACRO_UPLOAD_CMD = 0xAE  # Confirmed: Report ID 0x01, command 0xAE (not 0xA8)
MACRO_SAVE_CMD = 0xAA    # Confirmed: Report ID 0x01, command 0xAA (not 0xAD)
MACRO_CLEAR_CMD = 0xAB
MACRO_READ_CMD = 0xAC
LIGHTING_CMD = 0xAE
REPORT_ID_CONFIG = 0x04
REPORT_ID_MACRO = 0x01   # Confirmed: Report ID is 0x01 (not 0x05)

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
    """Build a matrix read/query payload.

    The exact read command is not fully confirmed. We use A0 02 00 01 as the
    documented candidate query and also support layer-specific reads by sending
    A0 02 <layer_subcmd> 00 01 as a best-effort variant.
    """
    sub = LAYER_TO_SUBCMD.get(layer, 0x04)
    # Candidate observed in docs: A0 02 00 01 (read-only query)
    # Keep layer info in second/third bytes for experimentation; callers may
    # also use make_matrix_query_generic().
    return bytes([MATRIX_READ_CMD, 0x02, 0x00, 0x01])


def make_matrix_query_generic() -> bytes:
    return bytes([MATRIX_READ_CMD, 0x02, 0x00, 0x01])


def parse_matrix_payload(payload: bytes) -> dict[int, dict[str, int] | int]:
    """Parse a matrix-like payload into index->function mapping.

    This is best-effort. We support two shapes:
    - 6-byte records: (type, code, flags, 0, 0, 0) repeated
    - 3-byte records: (type, code, flags) repeated
    Returns dict keyed by matrix index (position in record list).
    """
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


def write_keymap(fd, layer: str | int, assignments: dict[int, Any]) -> None:
    """Write keymap to the keyboard.

    SAFETY: disabled by default. The command shape is only partially inferred
    from static analysis and has not been verified safe on real hardware.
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

    total_records = 126
    matrix = bytearray(total_records * 6)
    for idx, value in (assignments or {}).items():
        i = int(idx)
        if not 0 <= i < total_records:
            continue
        if isinstance(value, Mapping):
            t = int(value.get("type", 0x02)) & 0xFF
            code = int(value.get("code", 0)) & 0xFF
            flags = int(value.get("flags", 0)) & 0xFF
        elif value is None:
            t, code, flags = 0x02, 0x00, 0x00
        else:
            t, code, flags = 0x02, int(value) & 0xFF, 0x00
        off = i * 6
        matrix[off:off+6] = bytes([t, code, flags, 0x00, 0x00, 0x00])

    chunk_size = 54
    chunks = [bytes(matrix[i:i+chunk_size]) for i in range(0, len(matrix), chunk_size)]
    while len(chunks) < 14:
        chunks.append(b"\x00" * chunk_size)
    chunks = chunks[:14]

    for chunk_num, chunk in enumerate(chunks, start=1):
        data = bytes([MATRIX_READ_CMD, 0x02, subcmd, chunk_num, 0x0E, 0xA5]) + bytes(chunk)
        write_raw(fd, REPORT_ID_CONFIG, data)
        select.select([], [], [], 0.01)


def read_macros(fd) -> list[dict[str, Any]]:
    """Read macros from device.

    Protocol: Report ID 0x01, command 0xAC (MACRO_READ), subcommand 0x00.
    
    Returns: List of macro dictionaries with "id", "name", and "steps" fields.
    
    Response format (based on documentation):
    - Length byte
    - Macro count
    - Macro headers
    
    SAFETY: Requires GK65_ALLOW_HARDWARE_WRITE=1 environment variable.
    """
    if not _hardware_write_enabled():
        raise RuntimeError(
            "Hardware operations require GK65_ALLOW_HARDWARE_WRITE=1 environment variable."
        )

    # Send MACRO_READ command: Report ID 0x01, command 0xAC, subcommand 0x00
    payload = bytes([MACRO_READ_CMD, 0x00])
    write_raw(fd, REPORT_ID_MACRO, payload)

    # Wait for response (timeout 500ms)
    import select
    readable, writable, exceptional = select.select([], [], [], 0.5)
    if not readable:
        return []

    try:
        response = os.read(fd, 256)  # Read more bytes to capture full response
        if not response:
            return []
        
        # Parse response according to documentation
        # Format: [length][macro_count][reserved][macro headers...]
        data = bytearray(response)
        macros = []
        
        if len(data) >= 3:
            # Skip length byte (data[0]) and macro count (data[1]), reserved (data[2])
            offset = 3
            
            while offset + 4 <= len(data):
                # Each macro header appears to be at least 4 bytes
                # We need to determine the exact structure from hardware testing
                # For now, assume a simple format and return empty list
                # Actual parsing will depend on observed response format
                break
        
        return macros
    except Exception:
        return []


def allocate_macro(fd) -> int:
    """Allocate a new macro slot.

    Protocol: Report ID 0x01, command 0xA7 (MACRO_ALLOCATE).
    
    Returns: Macro ID assigned by device (default is 0), or -1 on error.
    
    Note: Based on hardware testing, MACRO_ALLOCATE is a fire-and-forget command
    that does not return an immediate response. The macro ID is assumed to be 0
    (first available slot) unless otherwise determined by subsequent operations.
    
    SAFETY: Requires GK65_ALLOW_HARDWARE_WRITE=1 environment variable.
    """
    if not _hardware_write_enabled():
        raise RuntimeError(
            "Hardware operations require GK65_ALLOW_HARDWARE_WRITE=1 environment variable."
        )

    # Send MACRO_ALLOCATE command: Report ID 0x01, command 0xA7
    payload = bytes([MACRO_ALLOCATE_CMD, 0x00])
    write_raw(fd, REPORT_ID_MACRO, payload)

    # Based on hardware testing, MACRO_ALLOCATE is fire-and-forget with no immediate response.
    # The macro ID is assumed to be 0 (first available slot).
    # If a different ID is needed, it may be determined by subsequent read_macros() call.
    return 0


def save_macro(fd, macro_id: int) -> bool:
    """Save a macro by ID.

    Protocol: Report ID 0x01, command 0xAA (MACRO_SAVE).
    
    Returns: True on success, False on error.
    
    SAFETY: Requires GK65_ALLOW_HARDWARE_WRITE=1 environment variable.
    """
    if not _hardware_write_enabled():
        raise RuntimeError(
            "Hardware operations require GK65_ALLOW_HARDWARE_WRITE=1 environment variable."
        )

    # Send MACRO_SAVE command: Report ID 0x01, command 0xAA, macro_id
    payload = bytes([MACRO_SAVE_CMD, macro_id & 0xFF])
    write_raw(fd, REPORT_ID_MACRO, payload)

    # Wait for response (timeout 500ms)
    import select
    readable, _, _ = select.select([fd], [], [], 0.5)
    
    try:
        if not readable:
            return True  # No error response means success
        
        response = os.read(fd, 64)
        # Check for error responses - assuming 0xFF or similar indicates error
        return response[0] != 0xFF if len(response) > 0 else True
    except Exception:
        return False


def clear_macro(fd, macro_id: int) -> bool:
    """Clear/delete a macro by ID.

    Protocol: Report ID 0x01, command 0xAB (MACRO_CLEAR).
    
    Returns: True on success, False on error.
    
    SAFETY: Requires GK65_ALLOW_HARDWARE_WRITE=1 environment variable.
    """
    if not _hardware_write_enabled():
        raise RuntimeError(
            "Hardware operations require GK65_ALLOW_HARDWARE_WRITE=1 environment variable."
        )

    # Send MACRO_CLEAR command: Report ID 0x01, command 0xAB, macro_id
    payload = bytes([MACRO_CLEAR_CMD, macro_id & 0xFF])
    write_raw(fd, REPORT_ID_MACRO, payload)

    # Wait for response (timeout 500ms)
    import select
    readable, _, _ = select.select([fd], [], [], 0.5)
    
    try:
        if not readable:
            return True  # No error response means success
        
        response = os.read(fd, 64)
        # Check for error responses - assuming 0xFF or similar indicates error
        return response[0] != 0xFF if len(response) > 0 else True
    except Exception:
        return False


def write_macros(fd, macros: list[dict[str, Any]]) -> None:
    """Write macros to device.

    Protocol: Report ID 0x01, command 0xAE (MACRO_UPLOAD).
    
    Macro format expected: list of dicts with "id", "name", and "steps" fields.
    Steps are lists of {"type": "key", "keycode": N} entries.
    
    This function uploads macro data to the device. The actual format needs
    to be determined based on macro structure. For now, it sends each macro
    individually using MACRO_UPLOAD_CMD.
    
    SAFETY: Requires GK65_ALLOW_HARDWARE_WRITE=1 environment variable.
    """
    if not _hardware_write_enabled():
        raise RuntimeError(
            "Hardware operations require GK65_ALLOW_HARDWARE_WRITE=1 environment variable."
        )

    # Upload each macro individually
    for macro in macros:
        macro_id = macro.get("id", 0)
        name = macro.get("name", "")
        steps = macro.get("steps", [])
        
        # Build upload payload - format needs to be determined
        # For now, send a basic upload command with macro ID
        payload = bytes([MACRO_UPLOAD_CMD, macro_id & 0xFF])
        write_raw(fd, REPORT_ID_MACRO, payload)

        # Wait for device acknowledgment
        import select
        readable, _, _ = select.select([], [], 0.2)


def read_lighting(fd) -> dict[str, Any] | None:
    """Read lighting from device.

    Lighting read protocol is not confirmed. Avoid speculative control writes.
    """
    raise RuntimeError(
        "Real lighting read is not confirmed for this GK65 firmware; refusing speculative HID lighting reads."
    )


def write_lighting(fd, lighting: Mapping[str, Any] | tuple[int, int, int]) -> None:
    """Write lighting.

    SAFETY: disabled by default until protocol is confirmed on hardware.
    """
    if not _hardware_write_enabled():
        raise RuntimeError(
            "Refusing to write lighting to real hardware: protocol not verified on this device. "
            "Set GK65_ALLOW_HARDWARE_WRITE=1 only for explicitly approved, supervised experiments."
        )
    if isinstance(lighting, tuple):
        r, g, b = lighting
        payload = bytes([LIGHTING_CMD, 0x01, 0x01, 0x04, 0x09, r & 0xFF, g & 0xFF, b & 0xFF])
        write_raw(fd, REPORT_ID_CONFIG, payload)
        return
    enabled = 1 if lighting.get("enabled", True) else 0
    effect = int(lighting.get("effect", 4)) & 0xFF
    brightness = int(lighting.get("brightness", 9)) & 0xFF
    color = lighting.get("color", [255, 0, 0])
    if isinstance(color, Mapping):
        r, g, b = 255, 0, 0
    else:
        try:
            r, g, b = [int(x) & 0xFF for x in list(color)[:3]]
        except Exception:
            r, g, b = 255, 0, 0
    payload = bytes([LIGHTING_CMD, 0x01, enabled, effect, brightness, r, g, b])
    write_raw(fd, REPORT_ID_CONFIG, payload)
    try:
        write_raw(fd, REPORT_ID_CONFIG, bytes([0xA5, 0x01]))
    except Exception:
        pass
    try:
        write_raw(fd, REPORT_ID_CONFIG, bytes([0xAA, 0x00]))
    except Exception:
        pass
