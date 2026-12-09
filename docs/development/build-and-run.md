# Build and Run

## Run from the source tree

```bash
PYTHONPATH=src python3 -m gk65
```

or install the package and use the entry point:

```bash
pip install -e .
gk65
```

Backends and device options:

```bash
python3 -m gk65 --list-devices          # enumerate GK65 HID interfaces
python3 -m gk65 --backend hardware      # use the physical GK65
python3 -m gk65 --device /dev/hidraw4   # explicit vendor config interface
python3 -m gk65 --probe                # read-only matrix query
```

Send the built-in factory layout (base layer verified on hardware):

```bash
GK65_ALLOW_HARDWARE_WRITE=1 python3 -m gk65 --send-default-layout
GK65_ALLOW_HARDWARE_WRITE=1 python3 -m gk65 --send-default-layout --layer both
```

The default backend is the in-memory mock. Hardware writes require
`GK65_ALLOW_HARDWARE_WRITE=1`. The base-layer write was verified on a real GK65
(2026-12-08: all 14 chunks acknowledged), and the factory base+Fn restore
followed by `ResetMatrix` was verified on 2026-12-09 (Fn+1 → F1). A **custom**
Fn remap and macro binding are still unverified, and the firmware offers no
configuration read-back.

## Tests

```bash
python3 -m pytest -q
```

Hardware tests in `tests/test_hardware_macros.py` only run when
`GK65_ALLOW_HARDWARE_WRITE=1` is set.

## Build the AppImage

Prerequisites:

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/pip install pyinstaller
```

Build:

```bash
packaging/build-appimage.sh
```

The script freezes the application with PyInstaller, assembles an AppDir and
creates the AppImage with `appimagetool` (downloaded on first run). Output goes
to `${GK65_BUILD_DIR:-/tmp/opencode/gk65-appimage}/GK65.AppImage` by default, or
to the path given as the first argument.

Run the result:

```bash
./GK65.AppImage
```

On systems without libfuse2:

```bash
./GK65.AppImage --appimage-extract-and-run
```

## Verified status (2026-12-08)

- `GK65.AppImage --version` and `--list-devices` were executed successfully
  from inside the AppImage; it detected `/dev/hidraw3` and `/dev/hidraw4`.
- The GTK window launch could **not** be verified in this headless
  environment: even the source application fails to initialise under the
  Broadway backend here. Launch on a real desktop session is still required.
