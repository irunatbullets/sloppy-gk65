"""Macro editing pane.

The pane edits one macro at a time through the application controller.  It
contains no persistence or device code.
"""

from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk  # noqa: E402
from .icons import icon_button, icon_image, set_widget_icon  # noqa: E402

from ..application import AppController  # noqa: E402
from ..macro_recorder import MacroRecorder  # noqa: E402
from ..model.keymap import KeyFunction  # noqa: E402
from ..model.macro import Macro, MacroStep  # noqa: E402
from .key_chooser import KeyChooserDialog  # noqa: E402

DeleteCallback = Callable[[str], None]
ToastCallback = Callable[[str, str], None]


class MacroEditor(Adw.Bin):
    """Editor for a single macro, with step reordering."""

    def __init__(
        self,
        controller: AppController,
        on_delete: DeleteCallback,
        on_toast: ToastCallback,
    ) -> None:
        super().__init__()
        self._controller = controller
        self._on_delete = on_delete
        self._on_toast = on_toast
        self._macro_id: str | None = None
        self._refreshing = False
        self._step_rows: list[Gtk.Widget] = []
        self._recorder = MacroRecorder()

        self._name_row = Adw.EntryRow(title="Name")
        self._name_row.set_show_apply_button(True)
        # EntryRow has no subtitle in this libadwaita; use a tooltip.
        self._name_row.set_tooltip_text("Saved when you press Enter ✓ or click away")
        self._name_row.connect("apply", self._commit_name)
        self._name_row.connect("entry-activated", self._commit_name)
        # Also save when the field loses focus — including Tab onto the
        # apply tick, which is still *inside* the row.  Attaching to
        # the row missed that (focus only truly left on the second
        # Tab), so attach to the entry delegate (Gtk.Text) instead:
        # its leave fires as soon as the text field itself loses focus.
        name_focus = Gtk.EventControllerFocus()
        name_focus.connect("leave", self._on_name_focus)
        delegate = self._name_row.get_delegate()
        (delegate or self._name_row).add_controller(name_focus)

        # Playback modes as radio rows (mirroring the OEM utility's
        # trigger modes).  A combo row ellipsised these labels into
        # uselessness at this width; full titles + explanatory
        # subtitles in rows stay readable.  "once" is the OEM's
        # specific-cycle-times mode (count row below; 1 = play once).
        self._selected_loop_mode: str = "once"
        self._loop_buttons: dict[str, Gtk.CheckButton] = {}
        self._loop_rows: dict[str, Adw.ActionRow] = {}
        self._playback_group = Adw.PreferencesGroup(title="Playback")
        # The count row belongs to the first mode, so it sits directly
        # under it (and only appears when that mode is selected).
        self._count_row = Adw.SpinRow(
            title="Times to play",
            adjustment=Gtk.Adjustment(
                lower=1, upper=255, step_increment=1, page_increment=10
            ),
            digits=0,
        )
        self._count_row.set_numeric(True)
        self._count_row.connect("notify::value", self._on_count_changed)
        first_button: Gtk.CheckButton | None = None
        for mode, title, subtitle in (
            (
                "once",
                "Play specific number of times",
                "Play the macro the set number of times (1 = play once)",
            ),
            (
                "repeat",
                "Repeat until key is pressed again",
                "Keep repeating until the assigned key is pressed again",
            ),
            (
                "hold",
                "While held",
                "Keep repeating while the assigned key is held down",
            ),
        ):
            button = Gtk.CheckButton(group=first_button)
            if first_button is None:
                first_button = button
            button.set_valign(Gtk.Align.CENTER)
            button.connect(
                "toggled", lambda _b, m=mode: self._on_loop_toggled(m)
            )
            self._loop_buttons[mode] = button
            row = Adw.ActionRow(title=title, subtitle=subtitle)
            row.set_activatable(True)
            row.add_prefix(button)
            row.connect(
                "activated",
                lambda _r, m=mode: self._loop_buttons[m].set_active(True),
            )
            self._loop_rows[mode] = row
            self._playback_group.add(row)
            if mode == "once":
                self._playback_group.add(self._count_row)

        # Recording hold times: off (default) stamps every recorded
        # key with a quick uniform press; on keeps real durations.
        self._hold_switch = Adw.SwitchRow(
            title="Record hold times",
            subtitle=(
                "Off: recorded keys use a quick 10 ms press. "
                "On: keep your real press durations."
            ),
        )
        self._hold_switch.set_active(False)

        self._details_group = Adw.PreferencesGroup(title="Details")
        self._details_group.add(self._name_row)
        self._details_group.add(self._hold_switch)

        self._steps_group = Adw.PreferencesGroup(
            title="Steps",
            description="Key presses and delays play from top to bottom.",
        )
        add_key_button = Gtk.Button(label="Add Key")
        add_key_button.add_css_class("pill")
        add_key_button.add_css_class("compact-button")
        add_key_button.set_valign(Gtk.Align.CENTER)
        add_key_button.set_tooltip_text("Append a key press")
        add_key_button.connect("clicked", self._on_add_key)
        self._add_key_button = add_key_button
        add_delay_button = Gtk.Button(label="Add Delay")
        add_delay_button.add_css_class("pill")
        add_delay_button.add_css_class("compact-button")
        add_delay_button.set_valign(Gtk.Align.CENTER)
        add_delay_button.set_tooltip_text("Append a pause")
        add_delay_button.connect("clicked", self._on_add_delay)
        self._add_delay_button = add_delay_button
        # Record: raw capture from the passive evdev listener.  The
        # button carries icon + label; both swap Record <-> Stop.
        self._record_button = Gtk.Button()
        self._record_button.add_css_class("pill")
        self._record_button.add_css_class("compact-button")
        self._record_button.set_valign(Gtk.Align.CENTER)
        self._record_button.set_tooltip_text(
            "Record keys pressed on the GK65 keyboard as macro steps"
        )
        # Never take keyboard focus: while recording, Space/Enter must
        # reach the recorder (a focused button would re-trigger on
        # Space and stop the capture, discarding the pending press).
        self._record_button.set_focusable(False)
        self._record_button.connect("clicked", self._on_record_clicked)
        record_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._record_icon = icon_image("media-record-symbolic")
        record_box.append(self._record_icon)
        self._record_label = Gtk.Label(label="Record")
        record_box.append(self._record_label)
        self._record_button.set_child(record_box)
        header_buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        # Centre in the (tall) group header instead of stretching to
        # its full height — the fill default is what made these
        # buttons comically large.
        header_buttons.set_valign(Gtk.Align.CENTER)
        header_buttons.append(self._record_button)
        header_buttons.append(add_key_button)
        header_buttons.append(add_delay_button)
        self._steps_group.set_header_suffix(header_buttons)

        self._delete_button = Gtk.Button(label="Delete Macro")
        self._delete_button.add_css_class("destructive-action")
        self._delete_button.add_css_class("pill")
        self._delete_button.set_halign(Gtk.Align.START)
        self._delete_button.connect("clicked", self._on_delete_clicked)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        box.set_margin_top(18)
        box.set_margin_bottom(24)
        box.set_margin_start(18)
        box.set_margin_end(18)
        box.append(self._details_group)
        box.append(self._playback_group)
        box.append(self._steps_group)
        box.append(self._delete_button)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(720)
        clamp.set_tightening_threshold(520)
        clamp.set_child(box)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_vexpand(True)
        scrolled.set_child(clamp)
        self.set_child(scrolled)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    @property
    def macro_id(self) -> str | None:
        return self._macro_id

    def set_macro(self, macro_id: str | None) -> None:
        # Switching to a *different* macro stops recording (steps were
        # going into the old one); a same-macro refresh must not.
        if macro_id != self._macro_id:
            if self._recorder.is_recording:
                self.stop_recording()
            # Hold-times default to off (quick holds) for every macro;
            # the switch never carries over from the previous macro.
            switch = getattr(self, "_hold_switch", None)
            if switch is not None:
                switch.set_active(False)
        self._macro_id = macro_id
        self.refresh()

    # ------------------------------------------------------------------
    # Recording (raw capture from the passive evdev listener)
    # ------------------------------------------------------------------
    @property
    def is_recording(self) -> bool:
        return self._recorder.is_recording

    def start_recording(self) -> None:
        if self._macro_id is None or self._recorder.is_recording:
            return
        self._recorder.record_hold = self._hold_switch.get_active()
        self._recorder.start()
        self._sync_recording_ui()
        self._on_toast(
            "Recording — press keys on the GK65 keyboard; they are added "
            "as steps (gaps over 150 ms become delays). Click Stop when done.",
            "info",
        )

    def stop_recording(self) -> None:
        if not self._recorder.is_recording:
            return
        self._recorder.stop()
        # Back to the safe default for the next recording.
        self._hold_switch.set_active(False)
        self._sync_recording_ui()
        self.refresh()

    def record_event(self, code: int, value: int) -> None:
        """Feed one evdev event from the window's input monitor."""
        steps = self._recorder.feed(code, value)
        if not steps or self._macro_id is None:
            return
        if not self._controller.append_macro_steps(self._macro_id, steps):
            self.stop_recording()
            self._on_toast(
                "Recording stopped: the macro is full (500 steps). "
                "Delete some steps to record more.",
                "warning",
            )

    def _on_record_clicked(self, _button: Gtk.Button) -> None:
        if self._recorder.is_recording:
            self.stop_recording()
        else:
            self.start_recording()

    def _sync_recording_ui(self) -> None:
        recording = self._recorder.is_recording
        if recording:
            set_widget_icon(self._record_icon, "media-playback-stop-symbolic")
            self._record_label.set_text("Stop")
            self._record_button.add_css_class("suggested-action")
            self._steps_group.set_description(
                "Recording… type on the GK65 keyboard — steps appear as "
                "you press keys. Click Stop when you are done."
            )
        else:
            set_widget_icon(self._record_icon, "media-record-symbolic")
            self._record_label.set_text("Record")
            self._record_button.remove_css_class("suggested-action")
            self._steps_group.set_description(
                "Key presses and delays play from top to bottom."
            )
        # Lock editing controls while recording so steps cannot be
        # mutated underneath the capture.
        self._add_key_button.set_sensitive(not recording)
        self._add_delay_button.set_sensitive(not recording)
        self._name_row.set_sensitive(not recording)
        self._hold_switch.set_sensitive(not recording)
        for row in self._loop_rows.values():
            row.set_sensitive(not recording)
        self._count_row.set_sensitive(
            not recording and self._selected_loop_mode == "once"
        )
        self._delete_button.set_sensitive(not recording)
        self._record_button.set_sensitive(self._macro_id is not None)

    def refresh(self) -> None:
        if self._macro_id is None:
            return
        macro = self._controller.get_macro(self._macro_id)
        if macro is None:
            return

        self._refreshing = True
        try:
            if not self._name_row.has_focus():
                self._name_row.set_text(macro.name)
            self._selected_loop_mode = macro.loop_mode
            self._loop_buttons[macro.loop_mode].set_active(True)
            # Always visible (it anchors the specific-times radio);
            # greyed out unless that mode is selected.
            self._count_row.set_visible(True)
            self._count_row.set_sensitive(
                macro.loop_mode == "once" and not self._recorder.is_recording
            )
            self._count_row.set_value(macro.loop_count)
        finally:
            self._refreshing = False

        self._rebuild_steps(macro)

    # ------------------------------------------------------------------
    # Steps
    # ------------------------------------------------------------------
    def _clear_step_rows(self) -> None:
        for row in self._step_rows:
            self._steps_group.remove(row)
        self._step_rows.clear()

    def _rebuild_steps(self, macro: Macro) -> None:
        self._clear_step_rows()
        if not macro.steps:
            row = Adw.ActionRow(
                title="No steps yet",
                subtitle="Add a key press or a delay to build this macro.",
            )
            row.set_sensitive(False)
            self._steps_group.add(row)
            self._step_rows.append(row)
            return

        for index, step in enumerate(macro.steps):
            row = self._build_step_row(index, step)
            self._steps_group.add(row)
            self._step_rows.append(row)

    def _build_step_row(self, index: int, step: MacroStep) -> Adw.ActionRow:
        row = Adw.ActionRow(title=step.label)
        prefix = Gtk.Label(label=f"{index + 1}")
        prefix.add_css_class("dim-label")
        prefix.set_width_chars(2)
        row.add_prefix(prefix)

        editable = not self._recorder.is_recording
        up = icon_button("go-up-symbolic")
        up.add_css_class("flat")
        up.set_tooltip_text("Move step up")
        up.set_sensitive(editable and index > 0)
        up.connect("clicked", lambda _button: self._move_step(index, index - 1))

        down = icon_button("go-down-symbolic")
        down.add_css_class("flat")
        down.set_tooltip_text("Move step down")
        down.set_sensitive(
            editable and index < len(self._macro_steps()) - 1
        )
        down.connect("clicked", lambda _button: self._move_step(index, index + 1))

        remove = icon_button("user-trash-symbolic")
        remove.add_css_class("flat")
        remove.set_tooltip_text("Remove step")
        remove.set_sensitive(editable)
        remove.connect("clicked", lambda _button: self._remove_step(index))

        row.add_suffix(up)
        row.add_suffix(down)
        row.add_suffix(remove)
        return row

    def _macro_steps(self) -> list[MacroStep]:
        macro = self._current_macro()
        return macro.steps if macro else []

    def _current_macro(self) -> Macro | None:
        if self._macro_id is None:
            return None
        return self._controller.get_macro(self._macro_id)

    def _move_step(self, source: int, destination: int) -> None:
        if self._macro_id is None or destination < 0:
            return
        if destination >= len(self._macro_steps()):
            return
        self._controller.move_macro_step(self._macro_id, source, destination)

    def _remove_step(self, index: int) -> None:
        if self._macro_id is None:
            return
        self._controller.remove_macro_step(self._macro_id, index)

    # ------------------------------------------------------------------
    # Details
    # ------------------------------------------------------------------
    def _on_name_focus(self, _controller: Gtk.EventControllerFocus) -> None:
        self._commit_name(self._name_row)

    def _commit_name(self, _row: Adw.EntryRow) -> None:
        if self._macro_id is None or self._refreshing:
            return
        macro = self._current_macro()
        if macro is None:
            return
        name = self._name_row.get_text().strip()
        if not name or name == macro.name:
            self._name_row.set_text(macro.name)
            return
        if not self._controller.rename_macro(self._macro_id, name):
            self._name_row.set_text(macro.name)

    def _on_loop_toggled(self, mode: str) -> None:
        if self._refreshing or self._macro_id is None:
            return
        if not self._loop_buttons[mode].get_active():
            return  # the newly-active button of the group reports instead
        self._selected_loop_mode = mode
        self._controller.set_macro_loop(
            self._macro_id,
            mode,
            int(self._count_row.get_value()) if mode == "once" else None,
        )

    def _on_count_changed(self, row: Adw.SpinRow, _pspec: object) -> None:
        if self._refreshing or self._macro_id is None:
            return
        if self._selected_loop_mode != "once":
            return
        self._controller.set_macro_loop(self._macro_id, "once", int(row.get_value()))

    # ------------------------------------------------------------------
    # Add steps
    # ------------------------------------------------------------------
    def _on_add_key(self, _button: Gtk.Button) -> None:
        if self._macro_id is None:
            return
        chooser = KeyChooserDialog(
            physical_label="macro step",
            current_keycode=None,
            on_choice=self._on_key_chosen,
            with_modifiers=True,
        )
        chooser.present(self)

    def _on_key_chosen(self, kind: str, keycode: object | None) -> None:
        # Chooser forms: ("key", (code, modifiers)) when its modifier
        # chips were used, ("key", int) legacy, and ("function",
        # KeyFunction) for typed rows. Reset/Disable choices add nothing.
        if self._macro_id is None:
            return
        code: int | None = None
        modifiers: tuple[int, ...] = ()
        if kind == "key" and isinstance(keycode, tuple) and len(keycode) == 2:
            code, modifiers = int(keycode[0]), tuple(int(m) for m in keycode[1])
        elif kind == "key" and isinstance(keycode, int):
            code = keycode
        elif (
            kind == "function"
            and isinstance(keycode, KeyFunction)
            and keycode.is_standard
        ):
            code = keycode.code
        if code is None:
            return
        self._controller.add_macro_key(
            self._macro_id, code, modifiers=modifiers
        )

    def _on_add_delay(self, _button: Gtk.Button) -> None:
        if self._macro_id is None:
            return
        dialog = Adw.AlertDialog(
            heading="Add Delay",
            body="Pause between macro steps, in milliseconds.",
        )
        spin = Gtk.SpinButton.new_with_range(0, 60_000, 10)
        spin.set_value(100)
        spin.set_numeric(True)
        dialog.set_extra_child(spin)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("add", "Add Delay")
        dialog.set_response_appearance("add", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("add")
        dialog.set_close_response("cancel")

        def on_response(_dialog: Adw.AlertDialog, response: str) -> None:
            if response == "add" and self._macro_id is not None:
                self._controller.add_macro_delay(
                    self._macro_id, int(spin.get_value())
                )

        dialog.connect("response", on_response)
        dialog.present(self)

    def _on_delete_clicked(self, _button: Gtk.Button) -> None:
        if self._macro_id is not None:
            self._on_delete(self._macro_id)
