#!/usr/bin/env bash
# Build a distributable GK65 AppImage.
#
# Requirements:
#   - a venv with PyInstaller:  python3 -m venv --system-site-packages .venv
#                              .venv/bin/pip install pyinstaller
#   - curl (to download appimagetool on first run)
#   - 'file' (a minimal shim in packaging/tools is used automatically if the
#     host does not provide it)
#
# Usage: packaging/build-appimage.sh [OUTPUT.AppImage]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="${GK65_BUILD_DIR:-/tmp/opencode/gk65-appimage}"
VENV="${GK65_VENV:-$ROOT/.venv}"
PYINSTALLER="$VENV/bin/pyinstaller"
APPIMAGETOOL="$WORK/appimagetool.AppImage"
DIST="$WORK/dist"
APPDIR="$WORK/GK65.AppDir"
OUT="${1:-$WORK/GK65.AppImage}"
ARCH="$(uname -m)"

if [[ ! -x "$PYINSTALLER" ]]; then
    echo "error: PyInstaller not found at $PYINSTALLER" >&2
    echo "       create a venv with: python3 -m venv --system-site-packages .venv" >&2
    echo "       and install it:     .venv/bin/pip install pyinstaller" >&2
    exit 1
fi

mkdir -p "$WORK"

if [[ ! -x "$APPIMAGETOOL" ]]; then
    echo "Downloading appimagetool..."
    curl -sSL -o "$APPIMAGETOOL" \
        "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
    chmod +x "$APPIMAGETOOL"
fi

if ! command -v file >/dev/null 2>&1; then
    export PATH="$ROOT/packaging/tools:$PATH"
fi

echo "Freezing the application with PyInstaller..."
# --collect-all gi + explicit hidden imports: the app imports gi lazily
# (only on the GUI path), which PyInstaller's static analysis misses;
# without this the AppImage dies with "No module named 'gi'" on launch.
# The Gtk 4.0 hook in packaging/hooks then collects typelibs/binaries.
"$PYINSTALLER" --noconfirm --clean --windowed --name GK65 --onedir \
    --collect-all gi \
    --hidden-import gi.repository.Gtk \
    --hidden-import gi.repository.Adw \
    --hidden-import gi.repository.Gdk \
    --hidden-import gi.repository.Gio \
    --hidden-import gi.repository.GLib \
    --hidden-import gi.repository.Pango \
    --hidden-import gi.repository.PangoCairo \
    --paths "$ROOT/src" \
    --additional-hooks-dir "$ROOT/packaging/hooks" \
    --add-data "$ROOT/src/gk65/data/gk65_layout.json:gk65/data" \
    --add-data "$ROOT/src/gk65/ui/style.css:gk65/ui" \
    --workpath "$WORK/pyinstaller-build" \
    --distpath "$DIST" \
    --specpath "$WORK/spec" \
    "$ROOT/packaging/launcher.py" >"$WORK/pyinstaller.log"

echo "Assembling the AppDir..."
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin"
cp -a "$DIST/GK65/." "$APPDIR/usr/bin/"
cp "$ROOT/packaging/gk65.png" "$APPDIR/gk65.png"
cat > "$APPDIR/gk65.desktop" <<'DESKTOP'
[Desktop Entry]
Name=GK65 Keyboard
Comment=Key remapping and macro editor for the GK65 keyboard
Exec=GK65
Icon=gk65
Terminal=false
Type=Application
Categories=Utility;Settings;
DESKTOP
cat > "$APPDIR/AppRun" <<'APPRUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/GK65" "$@"
APPRUN
chmod +x "$APPDIR/AppRun"

echo "Creating the AppImage..."
ARCH="$ARCH" APPIMAGE_EXTRACT_AND_RUN=1 \
    "$APPIMAGETOOL" "$APPDIR" "$OUT" >"$WORK/appimagetool.log"

echo "Built: $OUT"
