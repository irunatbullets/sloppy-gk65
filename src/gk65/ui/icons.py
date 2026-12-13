"""Bundled symbolic icons (theme-independent).

Icon *names* only resolve if the user's icon theme provides them
(and inside the AppImage there may be no usable theme at all), so the
SVGs this app uses are bundled in ``gk65/ui/icons/`` (copied from the
Adwaita icon theme — see NOTICE there) and loaded directly.  Falls
back to theme lookup for any name without a bundled file.

The bundled Adwaita symbolic SVGs carry a hard-coded ink colour
(``#2e3436``).  Loaded as themed icons they get recoloured to the
theme foreground, but loaded as plain pixbufs (the GTK 4.14 path in
the AppImage) they stay dark — invisible on dark themes.  We
therefore substitute the ink with the Adwaita light/dark foreground
ourselves before decoding.
"""

from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("GdkPixbuf", "2.0")

from gi.repository import Adw, GdkPixbuf, Gtk  # noqa: E402

_ICON_DIR = Path(__file__).parent / "icons"

#: Ink colour used by the bundled Adwaita symbolic SVGs.
_BUNDLED_INK = b"#2e3436"


def _ink_color() -> bytes:
    """Foreground ink for symbolic icons in the current color scheme."""
    try:
        manager = Adw.StyleManager.get_default()
        dark = bool(manager is not None and manager.get_dark())
    except Exception:  # noqa: BLE001 - fall back to the light ink
        dark = False
    return b"#f6f5f4" if dark else _BUNDLED_INK


def _pixbuf_from_svg(
    path: Path, pixel_size: int = 16
) -> GdkPixbuf.Pixbuf | None:
    """Decode a bundled SVG, recoloured to the current theme ink.

    Decoded at the requested pixel size (the SVGs' native size is
    only 16px; the empty states request 64px, which previously
    upscaled a 16px bitmap).  Decoding at exactly the requested size
    matters because GtkImage draws PIXBUF storage at natural size —
    decoding at 2x made every 16px icon render at 32px in the
    AppImage's GTK 4.14 pixbuf path (profile buttons looked huge).
    """
    try:
        loader = GdkPixbuf.PixbufLoader.new_with_mime_type("image/svg+xml")
    except Exception:  # noqa: BLE001
        return None
    try:
        target = max(16, pixel_size)
        loader.set_size(target, target)
        data = path.read_bytes()
        ink = _ink_color()
        if ink != _BUNDLED_INK:
            data = data.replace(_BUNDLED_INK, ink)
        loader.write(data)
        loader.close()
        return loader.get_pixbuf()
    except Exception:  # noqa: BLE001
        return None


def icon_image(name: str, pixel_size: int = 16) -> Gtk.Image:
    """An image for a symbolic icon name, from the bundled SVG if present."""
    path = _ICON_DIR / f"{name}.svg"
    if path.exists():
        pixbuf = _pixbuf_from_svg(path, pixel_size)
        if pixbuf is not None:
            image = Gtk.Image.new_from_pixbuf(pixbuf)
        else:
            image = Gtk.Image.new_from_file(str(path))
        image.set_pixel_size(pixel_size)
        # GtkImage draws PIXBUF storage scaled to its allocation, and
        # a GtkButton allocates its full content area to the child —
        # without this the glyph fills the button (~2x too big, most
        # visible in the profile action row). Pin the allocation.
        image.set_size_request(pixel_size, pixel_size)
        image.set_halign(Gtk.Align.CENTER)
        image.set_valign(Gtk.Align.CENTER)
        return image
    image = Gtk.Image.new_from_icon_name(name)
    image.set_pixel_size(pixel_size)
    return image


def icon_button(name: str, pixel_size: int = 16) -> Gtk.Button:
    """A button containing a bundled symbolic icon."""
    button = Gtk.Button()
    button.set_child(icon_image(name, pixel_size))
    return button


def set_widget_icon(image: Gtk.Image, name: str, pixel_size: int = 16) -> None:
    """Point an existing Gtk.Image at a bundled (or theme) icon."""
    path = _ICON_DIR / f"{name}.svg"
    if path.exists():
        pixbuf = _pixbuf_from_svg(path, pixel_size)
        if pixbuf is not None:
            image.set_from_pixbuf(pixbuf)
        else:
            image.set_from_file(str(path))
        image.set_pixel_size(pixel_size)
        image.set_size_request(pixel_size, pixel_size)
        image.set_halign(Gtk.Align.CENTER)
        image.set_valign(Gtk.Align.CENTER)
    else:
        image.set_from_icon_name(name)
