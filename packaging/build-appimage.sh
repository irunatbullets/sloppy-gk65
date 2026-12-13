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

# Stamp the build version (release tag in CI via GK65_VERSION, else
# git describe) into the bundle; gk65.appinfo reads it at runtime so
# the shipped binary always reports its release version.
BUILD_VERSION="${GK65_VERSION:-}"
if [[ -z "$BUILD_VERSION" ]]; then
    BUILD_VERSION="$(git -C "$ROOT" describe --tags --always 2>/dev/null || true)"
fi
BUILD_VERSION="${BUILD_VERSION#v}"
[[ -n "$BUILD_VERSION" ]] || BUILD_VERSION="0.0.0-dev"
printf '%s\n' "$BUILD_VERSION" > "$WORK/version.txt"
echo "Stamping version $BUILD_VERSION into the bundle"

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
# Explicitly bundle the typelib files the GUI needs as well: the hook
# alone missed e.g. Gdk-4.0.typelib in the CI (Ubuntu) build, which
# died with "Namespace Gdk not available" at launch. They must land
# in gi_typelibs/: PyInstaller's gi runtime hook points
# GI_TYPELIB_PATH there (clobbering AppRun's export), so copies in
# any other directory are invisible at runtime.
# gi._gi_cairo provides the cairo.Context <-> GObject converter that
# PangoCairo needs; some distros' gi packages split it out and
# PyInstaller's analysis misses it (CI build died with "Couldn't find
# foreign struct converter for 'cairo.Context'"). Include it when present.
EXTRA_HIDDEN_IMPORTS=()
GI_PKG_DIR="$("$VENV/bin/python" -c 'import gi, os; print(os.path.dirname(gi.__file__))' 2>/dev/null || true)"
if [[ -n "$GI_PKG_DIR" ]] && ls "$GI_PKG_DIR"/_gi_cairo*.so >/dev/null 2>&1; then
    EXTRA_HIDDEN_IMPORTS+=(--hidden-import gi._gi_cairo)
    echo "Including gi._gi_cairo (cairo foreign converter)"
fi

TYPELIB_ARGS=()
for _dir in /usr/lib64/girepository-1.0 /usr/lib/x86_64-linux-gnu/girepository-1.0 /usr/lib/girepository-1.0; do
    if [[ -f "$_dir/Gtk-4.0.typelib" ]]; then
        for _t in Gtk-4.0 Gdk-4.0 Adw-1 Gio-2.0 GLib-2.0 GObject-2.0 \
                  Pango-1.0 PangoCairo-1.0 cairo-1.0 GdkPixbuf-2.0 HarfBuzz-1.0; do
            if [[ -f "$_dir/$_t.typelib" ]]; then
                TYPELIB_ARGS+=(--add-data "$_dir/$_t.typelib:gi_typelibs")
            fi
        done
        echo "Bundling typelibs from $_dir (${#TYPELIB_ARGS[@]} add-data args)"
        break
    fi
done
"$PYINSTALLER" --noconfirm --clean --windowed --name GK65 --onedir \
    "${TYPELIB_ARGS[@]}" \
    "${EXTRA_HIDDEN_IMPORTS[@]}" \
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
    --add-data "$WORK/version.txt:gk65/data" \
    --add-data "$ROOT/src/gk65/data/gk65_layout.json:gk65/data" \
    --add-data "$ROOT/src/gk65/ui/style.css:gk65/ui" \
    --add-data "$ROOT/src/gk65/ui/icons:gk65/ui/icons" \
    --workpath "$WORK/pyinstaller-build" \
    --distpath "$DIST" \
    --specpath "$WORK/spec" \
    "$ROOT/packaging/launcher.py" >"$WORK/pyinstaller.log"

echo "Assembling the AppDir..."
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin"
cp -a "$DIST/GK65/." "$APPDIR/usr/bin/"
cp "$ROOT/packaging/gk65.png" "$APPDIR/gk65.png"
# GNOME matches running apps to desktop files/icons by application ID
# (io.github.irunatbullets.gk65), so name the desktop file and icon after it —
# otherwise the dock/taskbar shows a generic icon for the AppImage.
cp "$ROOT/packaging/gk65.png" "$APPDIR/io.github.irunatbullets.gk65.png"
mkdir -p "$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp "$ROOT/packaging/gk65.png" \
    "$APPDIR/usr/share/icons/hicolor/256x256/apps/io.github.irunatbullets.gk65.png"
# Bundle the Adwaita symbolic icon theme: without it, symbolic icons
# render as missing-image glyphs inside the AppImage on hosts whose
# icon search path is not consulted the same way.
for _theme in /usr/share/icons/Adwaita; do
    if [[ -d "$_theme/symbolic" ]]; then
        mkdir -p "$APPDIR/usr/share/icons/Adwaita"
        cp "$_theme/index.theme" "$APPDIR/usr/share/icons/Adwaita/" 2>/dev/null || true
        cp -r "$_theme/symbolic" "$APPDIR/usr/share/icons/Adwaita/"
        echo "Bundled Adwaita symbolic icons from $_theme"
        break
    fi
done
# Bundle the gdk-pixbuf loaders (SVG/PNG/JPEG/...). PyInstaller's gi
# hook collected only the XPM loader on some hosts, and the loader
# path baked into the bundled GdkPixbuf points at the *build host's*
# loader directory — which does not exist, or has no SVG loader, on
# the target machine. Every SVG icon then renders as missing-image
# (user-reported on the CI-built AppImage, 2026-12-13). Copy the
# build host's loaders, drop any loaders.cache (its absolute
# build-host paths won't resolve inside the AppImage mount; without
# a cache gdk-pixbuf scans the module dir), and point
# GDK_PIXBUF_MODULEDIR at the bundled loaders from AppRun below.
PIXBUF_LOADER_DEST="$APPDIR/usr/bin/_internal/lib/gdk-pixbuf/loaders"
for _ldir in /usr/lib64/gdk-pixbuf-2.0/*/loaders \
             /usr/lib/x86_64-linux-gnu/gdk-pixbuf-2.0/*/loaders \
             /usr/lib/gdk-pixbuf-2.0/*/loaders; do
    if [[ -d "$_ldir" ]]; then
        mkdir -p "$PIXBUF_LOADER_DEST"
        cp -a "$_ldir"/. "$PIXBUF_LOADER_DEST"/
        rm -f "$PIXBUF_LOADER_DEST"/loaders.cache \
              "$APPDIR/usr/bin/_internal/lib/gdk-pixbuf/loaders.cache"
        echo "Bundled gdk-pixbuf loaders from $_ldir"
        break
    fi
done
# The SVG loader needs librsvg at runtime; make sure it is in the bundle.
for _lib in /usr/lib64/librsvg-2.so.2* /usr/lib/x86_64-linux-gnu/librsvg-2.so.2*; do
    if [[ -e "$_lib" && ! -e "$APPDIR/usr/bin/_internal/$(basename "$_lib")" ]]; then
        cp -a "$_lib" "$APPDIR/usr/bin/_internal/"
        echo "Bundled $(basename "$_lib") for the SVG pixbuf loader"
    fi
done
# Generate loaders.cache with bare loader filenames. Ubuntu's
# gdk-pixbuf 2.42 (the CI build's) discovers loaders from the cache;
# build-host absolute paths won't exist inside the AppImage mount.
# PyInstaller's gdk-pixbuf runtime hook overrides
# GDK_PIXBUF_MODULE_FILE to point at this bundled cache (verified in
# the frozen app), and bare entries are found by dlopen when AppRun
# puts the loaders dir on LD_LIBRARY_PATH. (Relative entries alone
# resolve against the process CWD and fail — verified.)
if [[ -d "$PIXBUF_LOADER_DEST" ]]; then
    _query="$(command -v gdk-pixbuf-query-loaders || command -v gdk-pixbuf-query-loaders-64 || true)"
    if [[ -z "$_query" ]]; then
        for _cand in /usr/lib/*/gdk-pixbuf-2.0/gdk-pixbuf-query-loaders; do
            if [[ -x "$_cand" ]]; then _query="$_cand"; break; fi
        done
    fi
    if [[ -n "$_query" && -x "$_query" ]]; then
        (cd "$PIXBUF_LOADER_DEST" && "$_query" ./libpixbufloader-*.so) \
            | sed -E 's#"[^"]*/(libpixbufloader-[^"]+)"#"\1"#g' \
            > "$APPDIR/usr/bin/_internal/lib/gdk-pixbuf/loaders.cache"
        echo "Generated pixbuf loaders.cache"
    else
        echo "WARNING: gdk-pixbuf-query-loaders not found; no loaders.cache generated" >&2
    fi
fi

cat > "$APPDIR/io.github.irunatbullets.gk65.desktop" <<'DESKTOP'
[Desktop Entry]
Name=GK65 Keyboard
Comment=Key remapping and macro editor for the GK65 keyboard
Exec=GK65
Icon=io.github.irunatbullets.gk65
Terminal=false
Type=Application
Categories=Utility;Settings;
DESKTOP
cat > "$APPDIR/AppRun" <<'APPRUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
export GI_TYPELIB_PATH="$HERE/usr/bin/_internal/gi_typelibs:$HERE/usr/bin/_internal/girepository-1.0${GI_TYPELIB_PATH:+:$GI_TYPELIB_PATH}"
export XDG_DATA_DIRS="$HERE/usr/share${XDG_DATA_DIRS:+:$XDG_DATA_DIRS}"
export GDK_PIXBUF_MODULEDIR="$HERE/usr/bin/_internal/lib/gdk-pixbuf/loaders"
# Bare loaders.cache entries are resolved by dlopen soname search;
# put the loaders dir on the search path so they are found. (The
# PyInstaller gdk-pixbuf runtime hook overrides
# GDK_PIXBUF_MODULE_FILE to the bundled loaders.cache regardless.)
export LD_LIBRARY_PATH="$HERE/usr/bin/_internal/lib/gdk-pixbuf/loaders${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "$HERE/usr/bin/GK65" "$@"
APPRUN
chmod +x "$APPDIR/AppRun"

echo "Creating the AppImage..."
ARCH="$ARCH" APPIMAGE_EXTRACT_AND_RUN=1 \
    "$APPIMAGETOOL" "$APPDIR" "$OUT" >"$WORK/appimagetool.log"

echo "Built: $OUT"
