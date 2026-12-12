"""Bundled symbolic icons (theme-independent).

Icon *names* only resolve if the user's icon theme provides them
(and inside the AppImage there may be no usable theme at all), so the
SVGs this app uses are bundled in ``gk65/ui/icons/`` (copied from the
Adwaita icon theme — see NOTICE there) and loaded directly.  Falls
back to theme lookup for any name without a bundled file.
"""

from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")

from gi.repository import Gtk  # noqa: E402

_ICON_DIR = Path(__file__).parent / "icons"


def icon_image(name: str, pixel_size: int = 16) -> Gtk.Image:
    """An image for a symbolic icon name, from the bundled SVG if present."""
    path = _ICON_DIR / f"{name}.svg"
    if path.exists():
        image = Gtk.Image.new_from_file(str(path))
        image.set_pixel_size(pixel_size)
        return image
    return Gtk.Image.new_from_icon_name(name)


def icon_button(name: str, pixel_size: int = 16) -> Gtk.Button:
    """A button containing a bundled symbolic icon."""
    button = Gtk.Button()
    button.set_child(icon_image(name, pixel_size))
    return button


def set_widget_icon(image: Gtk.Image, name: str, pixel_size: int = 16) -> None:
    """Point an existing Gtk.Image at a bundled (or theme) icon."""
    path = _ICON_DIR / f"{name}.svg"
    if path.exists():
        image.set_from_file(str(path))
        image.set_pixel_size(pixel_size)
    else:
        image.set_from_icon_name(name)
