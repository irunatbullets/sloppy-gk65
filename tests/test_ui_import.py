"""Import-level checks for the GTK layer.

Creating widgets requires a display, so these tests only verify that the UI
modules import and expose their public classes.  The Broadway smoke run in the
development notes exercises real widget construction.
"""

import pytest

gi = pytest.importorskip("gi")

try:
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
except ValueError:  # pragma: no cover - GTK not installed
    pytest.skip("GTK4/libadwaita not available", allow_module_level=True)

from gi.repository import Adw, Gtk  # noqa: E402

from gk65.appinfo import APP_ID, APP_NAME  # noqa: E402
from gk65.ui import KeyboardBoard, MacroEditor, MainWindow  # noqa: E402


def test_application_identity():
    assert APP_ID == "io.github.gk65.GK65"
    assert APP_NAME == "GK65"


def test_ui_classes_are_exposed():
    assert issubclass(KeyboardBoard, Gtk.DrawingArea)
    assert issubclass(MacroEditor, Adw.Bin)
    assert issubclass(MainWindow, Adw.ApplicationWindow)


def test_keycap_sheen_gradient_paints():
    """Regression: pycairo 1.28 has no Context.create_linear_gradient.

    Exercise the exact paint calls _draw uses for the keycap sheen on an
    offscreen surface (widget creation itself needs a display).
    """
    cairo = pytest.importorskip("cairo")
    from gk65.ui.keyboard_view import _linear_gradient, _rounded_rectangle

    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 80)
    cr = cairo.Context(surface)
    _rounded_rectangle(cr, 10, 10, 150, 40, 8)
    cr.set_source_rgba(0.2, 0.5, 0.9, 0.5)
    cr.fill_preserve()
    sheen = _linear_gradient(cr, 10, 10, 10, 50)
    sheen.add_color_stop_rgba(0.0, 1.0, 1.0, 1.0, 0.10)
    sheen.add_color_stop_rgba(0.5, 1.0, 1.0, 1.0, 0.0)
    cr.set_source(sheen)
    cr.fill_preserve()
    cr.set_source_rgba(0.0, 0.0, 0.0, 1.0)
    cr.set_line_width(1.0)
    cr.stroke()  # must not raise


def test_key_chooser_rows_are_activatable_for_click_selection():
    """Adw.ActionRow defaults to non-activatable; a click must still choose."""
    from gk65.ui.key_chooser import KeyChooserDialog

    dialog = KeyChooserDialog("A", 0x41, lambda kind, value: None)
    action_rows = [
        row for row in dialog._all_rows if hasattr(row, "set_subtitle")
    ]
    assert action_rows
    assert all(row.get_activatable() for row in action_rows)
