"""Import-level checks for the GTK layer.

Creating widgets requires a display, so these tests only verify that the UI
modules import and expose their public classes.  The Broadway smoke run in the
development notes exercises real widget construction.
"""

import pytest

gi = pytest.importorskip("gi")
# keyboard_view imports cairo at module level; without it the whole UI
# module cannot load, so skip rather than error during collection.
pytest.importorskip("cairo")

try:
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
except ValueError:  # pragma: no cover - GTK not installed
    pytest.skip("GTK4/libadwaita not available", allow_module_level=True)

from gi.repository import Adw, Gtk  # noqa: E402

from gk65.appinfo import APP_ID, APP_NAME  # noqa: E402
from gk65.ui import KeyboardBoard, MacroEditor, MainWindow  # noqa: E402


def test_application_identity():
    assert APP_ID == "io.github.irunatbullets.gk65"
    assert APP_NAME == "GK65"


def test_version_comes_from_build_stamp(tmp_path):
    """Release builds stamp the git tag into data/version.txt; the
    app reports that, falling back to the source constant otherwise."""
    from gk65.appinfo import _FALLBACK_VERSION, _load_version

    stamp = tmp_path / "version.txt"
    assert _load_version(stamp) == _FALLBACK_VERSION
    stamp.write_text("v2.3.4\n", encoding="utf-8")
    assert _load_version(stamp) == "2.3.4"


def test_ui_classes_are_exposed():
    assert issubclass(KeyboardBoard, Gtk.DrawingArea)
    assert issubclass(MacroEditor, Adw.Bin)
    assert issubclass(MainWindow, Adw.ApplicationWindow)


def test_keycap_paint_calls():
    """Exercise the exact paint calls _draw uses (shadow + fill + stroke)
    on an offscreen surface; widget creation itself needs a display."""
    cairo = pytest.importorskip("cairo")
    from gk65.ui.keyboard_view import _draw_centered_text, _rounded_rectangle

    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 80)
    cr = cairo.Context(surface)
    _rounded_rectangle(cr, 10, 11.5, 150, 40, 8)
    cr.set_source_rgba(0.0, 0.0, 0.0, 0.10)
    cr.fill()
    _rounded_rectangle(cr, 10, 10, 150, 40, 8)
    cr.set_source_rgba(0.2, 0.5, 0.9, 0.5)
    cr.fill_preserve()
    cr.set_source_rgba(0.0, 0.0, 0.0, 1.0)
    cr.set_line_width(1.0)
    cr.stroke()  # must not raise
    # Toy-text path (no PangoCairo converter needed) incl. ellipsising
    # a long label into a tiny width - must terminate and paint.
    _draw_centered_text(cr, "Bksp", 70, 42, 110, 12, True, (1, 1, 1, 1))
    _draw_centered_text(cr, "→ VeryLongTargetLabel", 160, 42, 24, 11, False, (1, 1, 1, 1))
    # Arrow glyphs via the Pango path, and again with the converter
    # missing (simulated) to exercise the toy fallback.
    _draw_centered_text(cr, "↑", 30, 42, 40, 12, False, (1, 1, 1, 1))
    from gk65.ui import keyboard_view

    original = keyboard_view.PangoCairo.create_layout

    def _boom(_cr):
        raise TypeError("Couldn't find foreign struct converter for 'cairo.Context'")

    keyboard_view.PangoCairo.create_layout = _boom
    try:
        _draw_centered_text(cr, "↑", 30, 42, 40, 12, False, (1, 1, 1, 1))
    finally:
        keyboard_view.PangoCairo.create_layout = original


def test_macro_add_key_accepts_chooser_function_choice():
    """Regression: the chooser emits ("function", KeyFunction) for every
    row; the macro editor used to listen only for ("key", int), so
    Add Key silently added nothing."""
    from gk65.application import AppController
    from gk65.model.keymap import KeyFunction
    from gk65.model.layout import gk65_layout
    from gk65.storage import MemoryProfileStore
    from gk65.ui.macro_editor import MacroEditor

    controller = AppController(
        layout=gk65_layout(), store=MemoryProfileStore()
    )
    macro = controller.create_macro("Test")
    assert macro is not None
    editor = MacroEditor(controller, on_delete=lambda _id: None, on_toast=lambda *_a: None)
    editor.set_macro(macro.id)
    editor._on_key_chosen("function", KeyFunction.standard(0x41))
    assert [step.keycode for step in controller.get_macro(macro.id).steps] == [0x41]
    # Combo form from the chooser's modifier chips: ("key", (code, mods)).
    editor._on_key_chosen("key", (0x43, (0x11,)))
    steps = controller.get_macro(macro.id).steps
    assert steps[-1].modifiers == (0x11,)
    assert steps[-1].label == "Key: Ctrl+C"
    # Reset/Disable choices add nothing (the two steps above remain).
    editor._on_key_chosen("reset", None)
    editor._on_key_chosen("disable", None)
    assert len(controller.get_macro(macro.id).steps) == 2


def test_macro_editor_recording_appends_steps():
    """Record button flow: evdev events become steps on the macro;
    switching macros stops recording, refreshing the same one doesn't."""
    from gk65.application import AppController
    from gk65.model.layout import gk65_layout
    from gk65.storage import MemoryProfileStore
    from gk65.ui.macro_editor import MacroEditor

    controller = AppController(
        layout=gk65_layout(), store=MemoryProfileStore()
    )
    macro = controller.create_macro("Recorded")
    other = controller.create_macro("Other")
    assert macro is not None and other is not None
    editor = MacroEditor(controller, on_delete=lambda _id: None, on_toast=lambda *_a: None)
    editor.set_macro(macro.id)

    editor.start_recording()
    assert editor.is_recording
    assert editor._record_label.get_text() == "Stop"
    # The Record button must not take focus: Space/Enter while it is
    # focused would re-trigger it and stop the capture mid-recording.
    assert not editor._record_button.get_focusable()
    # Ctrl+C then A, via record_event (evdev codes 29/46/30).
    editor.record_event(29, 1)   # Left Ctrl down
    editor.record_event(46, 1)   # C down
    editor.record_event(46, 0)   # C up -> step
    editor.record_event(29, 0)   # Ctrl up
    editor.record_event(30, 1)   # A down
    editor.record_event(30, 0)   # A up -> step
    steps = controller.get_macro(macro.id).steps
    # Hold-times switch defaults off: quick uniform 10 ms holds.
    assert [step.label for step in steps] == [
        "Key: Ctrl+C · hold 10 ms",
        "Key: A · hold 10 ms",
    ]
    assert all(step.hold_ms == 10 for step in steps)

    # Same-macro refresh (change events re-sync the editor) keeps going.
    editor.set_macro(macro.id)
    assert editor.is_recording
    # Switching macros stops recording.
    editor.set_macro(other.id)
    assert not editor.is_recording
    assert editor._record_label.get_text() == "Record"


def test_macro_editor_hold_switch_defaults_off():
    """Record hold times defaults to off (quick holds) for every
    macro and every recording; it never carries over."""
    from gk65.application import AppController
    from gk65.model.layout import gk65_layout
    from gk65.storage import MemoryProfileStore
    from gk65.ui.macro_editor import MacroEditor

    controller = AppController(
        layout=gk65_layout(), store=MemoryProfileStore()
    )
    first = controller.create_macro("First")
    second = controller.create_macro("Second")
    assert first is not None and second is not None
    editor = MacroEditor(controller, on_delete=lambda _id: None, on_toast=lambda *_a: None)
    editor.set_macro(first.id)
    assert not editor._hold_switch.get_active()
    editor._hold_switch.set_active(True)
    editor.start_recording()
    assert editor._recorder.record_hold
    editor.stop_recording()
    # Reset on stop...
    assert not editor._hold_switch.get_active()
    # ...and when switching macros.
    editor._hold_switch.set_active(True)
    editor.set_macro(second.id)
    assert not editor._hold_switch.get_active()
    assert not hasattr(editor, "_quick_holds_button")


def test_macro_editor_playback_radio_modes():
    """Playback is radio rows (not a combo whose long labels were
    ellipsised): selecting a row/radio updates the macro's loop mode,
    and the count row edits the specific-times count."""
    from gk65.application import AppController
    from gk65.model.layout import gk65_layout
    from gk65.storage import MemoryProfileStore
    from gk65.ui.macro_editor import MacroEditor

    controller = AppController(
        layout=gk65_layout(), store=MemoryProfileStore()
    )
    macro = controller.create_macro("Modes")
    assert macro is not None
    editor = MacroEditor(controller, on_delete=lambda _id: None, on_toast=lambda *_a: None)
    editor.set_macro(macro.id)
    assert editor._loop_buttons["once"].get_active()

    editor._loop_buttons["repeat"].set_active(True)
    assert controller.get_macro(macro.id).loop_mode == "repeat"
    # Times row stays visible but disabled outside specific-times.
    editor.refresh()
    assert editor._count_row.get_visible()
    assert not editor._count_row.get_sensitive()

    editor._loop_rows["hold"].emit("activated")
    assert controller.get_macro(macro.id).loop_mode == "hold"

    editor._loop_buttons["once"].set_active(True)
    editor.refresh()
    assert editor._count_row.get_visible()
    assert editor._count_row.get_sensitive()
    editor._count_row.set_value(3)
    stored = controller.get_macro(macro.id)
    assert stored.loop_mode == "once"
    assert stored.loop_count == 3
    assert stored.loop_label == "Play 3×"


def test_key_chooser_modifier_chips_report_with_key():
    from gk65.model.keymap import KeyFunction
    from gk65.ui.key_chooser import KeyChooserDialog

    received = []
    dialog = KeyChooserDialog(
        "macro step",
        None,
        lambda kind, value: received.append((kind, value)),
        with_modifiers=True,
    )
    dialog._modifier_buttons[0x11].set_active(True)  # Ctrl
    dialog._modifier_buttons[0x10].set_active(True)  # Shift
    dialog._choose("function", KeyFunction.standard(0x43))
    assert received == [("key", (0x43, (0x11, 0x10)))]


def test_key_chooser_macro_variants_carry_cycle_count():
    """OEM alignment: specific-times macros carry their count in the
    binding flags (firmware top byte); toggle/hold macros carry 0;
    the subtitle shows the real loop label."""
    from gk65.model.macro import Macro
    from gk65.ui.key_chooser import KeyChooserDialog

    timed = Macro.create("Timed")
    timed.set_loop("once", 3)
    toggle = Macro.create("Toggle")
    toggle.set_loop("repeat")
    held = Macro.create("Held")
    held.set_loop("hold")
    dialog = KeyChooserDialog(
        "P", None, lambda kind, value: None, macros=[timed, toggle, held]
    )
    fns = dialog._grouped["Macros"]
    assert [(f.type, f.code, f.flags) for f in fns] == [
        (0xF3, 1, 3),
        (0xF1, 2, 0),
        (0xF0, 3, 0),
    ]
    assert dialog._macro_meta[(0xF3, 1)] == "Play 3×"
    assert dialog._macro_meta[(0xF1, 2)] == "Repeat until pressed again"


def test_key_chooser_rows_are_activatable_for_click_selection():
    """Adw.ActionRow defaults to non-activatable; a click must still choose."""
    from gk65.ui.key_chooser import KeyChooserDialog

    dialog = KeyChooserDialog("A", 0x41, lambda kind, value: None)
    action_rows = [
        row for row in dialog._all_rows if hasattr(row, "set_subtitle")
    ]
    assert action_rows
    assert all(row.get_activatable() for row in action_rows)
