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
from .icons import icon_button, icon_image  # noqa: E402

from ..application import AppController  # noqa: E402
from ..model.keymap import KeyFunction  # noqa: E402
from ..model.macro import LOOP_MODES, Macro, MacroStep  # noqa: E402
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

        self._name_row = Adw.EntryRow(title="Name")
        self._name_row.set_show_apply_button(True)
        # EntryRow has no subtitle in this libadwaita; use a tooltip.
        self._name_row.set_tooltip_text("Saved when you press Enter ✓ or click away")
        self._name_row.connect("apply", self._commit_name)
        self._name_row.connect("entry-activated", self._commit_name)
        # Also save when the field loses focus (clicking elsewhere),
        # not only on the apply tick / Enter.
        name_focus = Gtk.EventControllerFocus()
        name_focus.connect("is-focus", self._on_name_focus)
        self._name_row.add_controller(name_focus)

        self._loop_row = Adw.ComboRow(title="Playback")
        self._loop_row.set_model(
            Gtk.StringList.new(["Play once", "Repeat", "While held"])
        )
        self._loop_row.connect("notify::selected", self._on_loop_changed)

        self._count_row = Adw.SpinRow(
            title="Repeat count",
            adjustment=Gtk.Adjustment(
                lower=1, upper=9_999, step_increment=1, page_increment=10
            ),
            digits=0,
        )
        self._count_row.set_numeric(True)
        self._count_row.connect("notify::value", self._on_count_changed)

        self._details_group = Adw.PreferencesGroup(title="Details")
        self._details_group.add(self._name_row)
        self._details_group.add(self._loop_row)
        self._details_group.add(self._count_row)

        self._steps_group = Adw.PreferencesGroup(
            title="Steps",
            description="Key presses and delays play from top to bottom.",
        )
        add_key_button = Gtk.Button(label="Add Key")
        add_key_button.add_css_class("pill")
        add_key_button.set_tooltip_text("Append a key press")
        add_key_button.connect("clicked", self._on_add_key)
        add_delay_button = Gtk.Button(label="Add Delay")
        add_delay_button.add_css_class("pill")
        add_delay_button.set_tooltip_text("Append a pause")
        add_delay_button.connect("clicked", self._on_add_delay)
        header_buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        header_buttons.append(add_key_button)
        header_buttons.append(add_delay_button)
        self._steps_group.set_header_suffix(header_buttons)

        # Modifier chips: toggled modifiers attach to the next key step
        # added (e.g. Ctrl + Add Key + C builds one Ctrl+C step).
        self._pending_modifiers: tuple[int, ...] = ()
        self._modifier_buttons: dict[int, Gtk.ToggleButton] = {}
        modifiers_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        modifiers_label = Gtk.Label(label="Modifiers for next key:")
        modifiers_label.add_css_class("dim-label")
        modifiers_bar.append(modifiers_label)
        for vk_code, mod_label in (
            (0x11, "Ctrl"),
            (0x10, "Shift"),
            (0x12, "Alt"),
            (0x5B, "Win"),
        ):
            toggle = Gtk.ToggleButton(label=mod_label)
            toggle.add_css_class("pill")
            toggle.set_tooltip_text(
                f"Hold {mod_label} while choosing the next key step"
            )
            toggle.connect("toggled", self._on_modifier_toggled)
            self._modifier_buttons[vk_code] = toggle
            modifiers_bar.append(toggle)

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
        box.append(modifiers_bar)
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
        self._macro_id = macro_id
        if hasattr(self, "_modifier_buttons"):
            self._clear_pending_modifiers()
        self.refresh()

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
            self._loop_row.set_selected(LOOP_MODES.index(macro.loop_mode))
            self._loop_row.set_subtitle(
                "Not yet verified on hardware — Repeat and While held work"
                if macro.loop_mode == "once"
                else ""
            )
            self._count_row.set_visible(macro.loop_mode == "repeat")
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

        up = icon_button("go-up-symbolic")
        up.add_css_class("flat")
        up.set_tooltip_text("Move step up")
        up.set_sensitive(index > 0)
        up.connect("clicked", lambda _button: self._move_step(index, index - 1))

        down = icon_button("go-down-symbolic")
        down.add_css_class("flat")
        down.set_tooltip_text("Move step down")
        down.set_sensitive(index < len(self._macro_steps()) - 1)
        down.connect("clicked", lambda _button: self._move_step(index, index + 1))

        remove = icon_button("user-trash-symbolic")
        remove.add_css_class("flat")
        remove.set_tooltip_text("Remove step")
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
    def _on_name_focus(self, controller: Gtk.EventControllerFocus, _pspec: object) -> None:
        if not controller.get_is_focus():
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

    def _on_loop_changed(self, row: Adw.ComboRow, _pspec: object) -> None:
        if self._refreshing or self._macro_id is None:
            return
        selected = row.get_selected()
        if selected < 0 or selected >= len(LOOP_MODES):
            return
        mode = LOOP_MODES[selected]
        self._controller.set_macro_loop(
            self._macro_id,
            mode,
            int(self._count_row.get_value()) if mode == "repeat" else None,
        )

    def _on_count_changed(self, row: Adw.SpinRow, _pspec: object) -> None:
        if self._refreshing or self._macro_id is None:
            return
        mode = LOOP_MODES[self._loop_row.get_selected()]
        if mode != "repeat":
            return
        self._controller.set_macro_loop(self._macro_id, "repeat", int(row.get_value()))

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
        )
        chooser.present(self)

    def _on_modifier_toggled(self, _button: Gtk.ToggleButton) -> None:
        self._pending_modifiers = tuple(
            vk_code
            for vk_code, toggle in self._modifier_buttons.items()
            if toggle.get_active()
        )

    def _clear_pending_modifiers(self) -> None:
        for toggle in self._modifier_buttons.values():
            toggle.set_active(False)
        self._pending_modifiers = ()

    def _on_key_chosen(self, kind: str, keycode: object | None) -> None:
        # The chooser reports typed choices as ("function", KeyFunction)
        # for every row (standard keys included); accept those, plus the
        # legacy ("key", int) form. Reset/Disable choices add nothing.
        if self._macro_id is None:
            return
        code: int | None = None
        if kind == "key" and isinstance(keycode, int):
            code = keycode
        elif (
            kind == "function"
            and isinstance(keycode, KeyFunction)
            and keycode.is_standard
        ):
            code = keycode.code
        if code is None:
            return
        if self._controller.add_macro_key(
            self._macro_id, code, modifiers=self._pending_modifiers
        ):
            self._clear_pending_modifiers()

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
