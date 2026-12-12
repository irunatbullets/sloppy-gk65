# GK65 Native

A native Linux application (Python, GTK4, libadwaita) for remapping keys,
managing macros and controlling the lighting of the Geeky GK65 keyboard
(USB `3532:c0c2`).

## Status

| Area | State |
|---|---|
| Key remapping UI | Works; any number of named profiles are saved locally |
| Sending the base keymap to hardware | **Verified** on a real GK65 (A→B remap confirmed by typing) |
| Configuration read-back | **Not supported by the firmware** (the OEM app is write-only) |
| Fn-layer write | Sparse Fn encoding decoded from the OEM LWKB builder and matched byte-for-byte to a real OEM USB capture (2026-12-12); a supervised hardware test of a custom Fn remap is still outstanding. No `ResetMatrix` is sent (it restores factory state) |
| Macro payload encoding | Decoded from the OEM app; upload acknowledged by the device (re-checked against the LWKB functions 2026-12-12) |
| Macro key binding | Implemented in the app (`0xF0`-`0xF3` records); **not yet verified on hardware** — record byte 3 for variant `0xF3` is not yet decoded; an OEM macro-bind capture in the Windows VM would settle it |
| Factory keymap restore | **Verified** on a real GK65 (2026-12-09 sequence with `ResetMatrix`; the app now restores via base + empty-sparse-Fn without it) |
| Lighting | Custom-mode per-key colours **verified** on hardware; simple effect parameters are accepted but showed no visible change |
| Side LED | Command shape decoded; argument meaning unknown |

## Requirements

- Python 3.10+ (developed with Python 3.15)
- GTK 4 and libadwaita 1.5+ with PyGObject
- For hardware mode: read/write access to the GK65 vendor interface
  (`/dev/hidraw*`, usually via a udev rule or group membership)

## Run from the source tree

Use the `./gk65` launcher in the repository root - it sets `PYTHONPATH` for you:

```bash
./gk65                          # launch the window (real keyboard if present)
./gk65 --backend mock           # simulated device
./gk65 --list-devices           # show HID interfaces
./gk65 --probe                  # read-only hardware probe
./gk65 --factory-reset --allow-write   # restore the factory keymap
```

The equivalent raw invocation is `PYTHONPATH=src python3 -m gk65 ...`.
If the package is installed (`pip install -e .`) the `gk65` command works from
anywhere.

The app prefers the real keyboard when it is attached. Without one it shows a
"Please plug in your keyboard" state; set `GK65_BACKEND=mock` (or pass
`--backend mock`) to keep working with the simulated device.

Profiles are stored in `$XDG_CONFIG_HOME/gk65/` (`~/.config/gk65/` by default)
as `layouts.json`, so the file can be kept in dotfiles. Data from the old
`~/.local/share/gk65/` location is migrated automatically.

## Send a layout to the keyboard

Writes to real hardware require an explicit opt-in:

```bash
GK65_ALLOW_HARDWARE_WRITE=1 PYTHONPATH=src python3 -m gk65 --backend hardware
```

Then use **Send Layout to Keyboard** (or `Ctrl+S`) in the window. Sending also
saves the active profile first. On real hardware this writes the base layer
and the sparse Fn layer (only custom Fn assignments; untouched keys keep
their firmware-default Fn functions), with no `ResetMatrix` afterwards.
Lighting is sent when it was modified, and macros are uploaded when a key is
bound to one. Use **Restore factory keymap** (or `--factory-reset`) to return
to the factory base matrix and clear custom Fn overrides.

The factory layout can also be sent from the command line:

```bash
GK65_ALLOW_HARDWARE_WRITE=1 PYTHONPATH=src python3 -m gk65 --send-default-layout
```

There is **no read-back** from this keyboard: the device acknowledges each
packet but cannot report its configuration. A wrong write cannot be undone
from Linux; the OEM Windows utility is the recovery path.

## Debugging in the terminal

The app logs to stderr when started from a terminal:

```bash
PYTHONPATH=src python3 -m gk65                # INFO: connects, sends, errors
GK65_DEBUG=1 PYTHONPATH=src python3 -m gk65   # DEBUG: adds full tracebacks
```

Full app against the real keyboard, with debug output and hardware writes
enabled:

```bash
GK65_DEBUG=1 GK65_ALLOW_HARDWARE_WRITE=1 PYTHONPATH=src python3 -m gk65 --backend hardware
```

Same with the simulated device (no keyboard attached):

```bash
GK65_DEBUG=1 GK65_BACKEND=mock PYTHONPATH=src python3 -m gk65
```

- `GK65_DEBUG=1` raises the log level to `DEBUG` (hardware failures then include
  the Python traceback).
- Without a terminal (for example when running the AppImage), the same logs go
  to `~/.local/state/gk65/gk65.log` (rotated at 1 MB with two backups).
  `GK65_LOG_PATH` overrides the location, and the Settings page shows it.
- The in-app **Settings → Debug logging** switch changes the level at runtime.
- Errors are always logged with their real message, e.g.
  `ERROR gk65.application: hardware write failed on base: ...`, so they can be
  copied from the terminal.

Other useful environment variables:

| Variable | Effect | Flag alternative |
|---|---|---|
| `GK65_BACKEND=mock\|hardware` | Force a backend instead of auto-detection | `--backend` |
| `GK65_DEVICE_PATH=/dev/hidraw4` | Use a specific hidraw node | `--device` |
| `GK65_LAYOUTS_PATH=/path/layouts.json` | Use a specific profile store | `--profile` |
| `GK65_ALLOW_HARDWARE_WRITE=1` | Allow writes to the physical keyboard | `--allow-write` |
| `GK65_DEBUG=1` | Debug logging | `--debug` |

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
AppImage for every `v*` tag, publishes it as a release asset and writes
automatically generated release notes; it can also be run manually.

## Documentation

- `docs/project/` - brief, roadmap, task tracker, session handover
- `docs/protocol.md` - HID protocol findings and confidence levels
- `docs/reverse-engineering/` - static analysis of the OEM Windows application
- `docs/firmware-recovery/` - recovery procedures and firmware investigation
- `docs/journal/` - dated engineering journal
- `docs/ui-review-checklist.md` - what to check in the alternative UI branch
