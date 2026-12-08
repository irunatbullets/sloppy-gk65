# GK65 Native

A native Linux application (Python, GTK4, libadwaita) for remapping keys and
managing macros on the Geeky GK65 keyboard (USB `3532:c0c2`).

## Status

| Area | State |
|---|---|
| Key remapping UI | Works against the mock device; layout profiles are saved locally |
| Sending the base keymap to hardware | **Verified** on a real GK65 (all 14 chunks acknowledged) |
| Configuration read-back | **Not supported by the firmware** (the OEM app is write-only) |
| Fn-layer write | **Not acknowledged** by this firmware (verified 2026-12-08) |
| Macro editor | Works locally; upload encoding is not decoded yet |
| Lighting | Out of scope in this revision |

## Requirements

- Python 3.10+ (developed with Python 3.15)
- GTK 4 and libadwaita 1.5+ with PyGObject
- For hardware mode: read/write access to the GK65 vendor interface
  (`/dev/hidraw*`, usually via a udev rule or group membership)

## Run from the source tree

```bash
PYTHONPATH=src python3 -m gk65                    # mock device (default)
PYTHONPATH=src python3 -m gk65 --backend hardware # real GK65
PYTHONPATH=src python3 -m gk65 --list-devices     # show HID interfaces
PYTHONPATH=src python3 -m gk65 --probe            # read-only hardware probe
```

The default backend is an in-memory mock, so the app is safe to run without a
keyboard attached.

## Send a layout to the keyboard

Writes to real hardware require an explicit opt-in:

```bash
GK65_ALLOW_HARDWARE_WRITE=1 PYTHONPATH=src python3 -m gk65 --backend hardware
```

Then use **Send Layout to Keyboard** in the window. Only the base layer is
written automatically; the Fn layer is sent only when it has local edits (this
firmware does not acknowledge Fn writes).

The factory layout can also be sent from the command line:

```bash
GK65_ALLOW_HARDWARE_WRITE=1 PYTHONPATH=src python3 -m gk65 --send-default-layout
```

There is **no read-back** from this keyboard: the device acknowledges each
matrix chunk but cannot report its configuration. A wrong write cannot be
undone from Linux; the OEM Windows utility is the recovery path.

## Tests

```bash
python3 -m pytest -q
```

Hardware tests are skipped unless `GK65_ALLOW_HARDWARE_WRITE=1` is set.

## Build the AppImage

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/pip install pyinstaller
packaging/build-appimage.sh
```

The GitHub Actions workflow (`.github/workflows/appimage.yml`) builds an
AppImage for every `v*` tag and publishes it as a release asset; it can also be
run manually.

## Documentation

- `docs/project/` - brief, roadmap, task tracker, session handover
- `docs/protocol.md` - HID protocol findings and confidence levels
- `docs/reverse-engineering/` - static analysis of the OEM Windows application
- `docs/journal/` - dated engineering journal
