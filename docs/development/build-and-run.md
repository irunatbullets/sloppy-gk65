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

The default backend is the in-memory mock. CLI hardware writes require
`GK65_ALLOW_HARDWARE_WRITE=1` (or `--allow-write`); GUI sends use an
in-app confirmation dialog instead. Base and Fn writes were verified on a
real GK65 (2026-12-08/09 for the old record format; corrected LWKB encoding
from 2026-12-12, byte-matched to OEM captures and in daily use since).
Macro binding playback is still unverified, and the firmware offers no
configuration read-back. (The 2026-12-09 factory restore's trailing
`ResetMatrix` restores factory data; it is no longer sent.)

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

## Verified status

- `GK65.AppImage --version` and `--list-devices` run successfully from
  inside the AppImage and detect the GK65 interfaces.
- **2026-12-12:** the GUI path was found broken in the frozen app (`gi`
  was not collected because the import is lazy; `ModuleNotFoundError: gi`).
  The build script now forces `--collect-all gi` plus hidden
  `gi.repository.*` imports, bundles the needed GI typelibs into
  `gi_typelibs/`, and includes `gi._gi_cairo` when present (Ubuntu splits
  it into `python3-gi-cairo`). Keycap text was switched from PangoCairo to
  cairo's toy text API so drawing does not need the cairo foreign
  converter at all. A CI-built AppImage (workflow run 49010666754) was
  downloaded and smoke-tested successfully (`--version`, `--list-devices`,
  GUI `--smoke-test` exit 0). **No release has been published yet** (no
  tags; manual dispatches produce expiring artifacts only) and a
  clean-machine launch without host GTK libraries is still unverified —
  the AppImage is not yet a fully self-contained distribution. A Flatpak
  manifest would be the robust route if that matters; the AppImage does
  pick up the host GTK theme, which a Flatpak sandbox largely cannot.
- The GTK window launch could **not** be verified in the headless agent
  environment (Broadway display init fails there, for the source app too).
  Launch on a real desktop session is still required for visual sign-off.
