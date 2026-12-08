# Agent progress

## 2026-12-07 - Hardware connection fix (session)

### Reported failure
- Hardware mode failed with: `failed to connect to gk65: name 'transport' is not defined`.

### Root cause (confirmed)
- `src/gk65/backend.py` used `transport.*` throughout `HardwareKeyboardBackend` but did not import the `transport` module.
- `HardwareKeyboardBackend.__init__` also contained a local `from . import transport` but `connect()`/other methods referenced `transport` as a module global; initialization was inconsistent and the global name was missing.

### Fix applied
- Added `from . import transport` at module scope in `src/gk65/backend.py`.
- Removed redundant local import in `HardwareKeyboardBackend.__init__`.
- Reworked hardware backend to own a `transport.HidTransport` instance (explicit lifecycle: connect/disconnect/close, fd owned by transport).
- Added `transport.HidTransport` with connection state, candidate selection, permission-aware error diagnostics, and cleanup.
- Added `transport.enumerate_devices()` and descriptor/VID-PID-based selection (no hardcoded `/dev/hidraw4`).
- Added `--list-devices` and `--device` CLI options; `GK65_DEVICE_PATH` env var supported.
- Improved connection errors to include candidate interfaces and OS/open/ioctl details (mode/uid/gid on open failure).

### Real device discovery (confirmed on this host)
Command:
- `PYTHONPATH=src python3 -m gk65 --list-devices`

Result:
- `/dev/hidraw3 role=other vid=3532 pid=c0c2 report04=False vendor_page=False name='RY Micro     Geeky GK65 gaming Keyboard' phys='usb-0000:36:00.4-2/input0'`
- `/dev/hidraw4 role=config vid=3532 pid=c0c2 report04=True vendor_page=True name='RY Micro     Geeky GK65 gaming Keyboard' phys='usb-0000:36:00.4-2/input1'`

This confirms enumeration selects the vendor config interface (report ID 0x04, usage page 0xFF00) by descriptor/VID/PID, not by hardcoded node name.

### Real hardware open/connect test (blocked by permissions)
Attempt:
- `PYTHONPATH=src python3 - <<'PY' ... HardwareKeyboardBackend().connect() ... PY`

Actual result (no NameError):
- `NotConnectedError: Failed to connect to GK65: GK65 vendor config interface not found/openable (VID 3532 PID C0C2). Candidates: /dev/hidraw4(config), /dev/hidraw3(kbd). Errors: /dev/hidraw4: open failed: [Errno 13] Permission denied: '/dev/hidraw4' (mode=0o0, uid=65534, gid=65534); /dev/hidraw3: open failed: [Errno 13] Permission denied: '/dev/hidraw3' (mode=0o0, uid=65534, gid=65534)`

Observed node permissions:
- `/dev/hidraw3` and `/dev/hidraw4` are `c--------- 0 nobody nobody` (not readable/writable by current user in this container).
- Other hidraw nodes (e.g. hidraw0-2,6) are openable; GK65 nodes are not.

### Status
- The original `transport is not defined` NameError is fixed.
- Real GK65 is detected/enumerated correctly.
- Actual HID open/read/write communication could not be verified in this session because the GK65 hidraw nodes are permission-denied in the current environment. No HID config writes were attempted.

### Next required step (environment/access)
- Provide read/write access to the GK65 vendor interface hidraw node (the one enumerated as `role=config`, currently `/dev/hidraw4`) inside this runtime, then rerun:
  - `PYTHONPATH=src python3 -m gk65 --backend hardware --list-devices`
  - a real passive/read smoke test (no config writes) before any write-path testing.

## 2026-12-08 - Update on device permissions

The 2026-12-07 finding that `/dev/hidraw3` and `/dev/hidraw4` were
permission-denied no longer applies. Both nodes are now `crw-rw----
nobody:nobody` and the local user is in group `nobody`; read-only access was
verified. Reports were also opened read-only with no data while idle.
