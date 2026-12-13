"""Keys page: keyboard board, live readout, selected-key inspector."""

from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Pango", "1.0")

from gi.repository import GLib, Gtk, Pango  # noqa: E402

from ..icons import icon_button, icon_image  # noqa: E402
from ...keycodes import iter_keys  # noqa: E402
from ..keyboard_view import KeyboardBoard, _board_target_label  # noqa: E402
from ...model.keymap import (  # noqa: E402
    FUNCTION_HARDWARE,
    FUNCTION_MEDIA,
    HARDWARE_FUNCTIONS,
    LAYER_BASE,
    LAYER_FN,
    LAYER_LABELS,
    MEDIA_FUNCTIONS,
    KeyFunction,
)


class KeysPage(Gtk.Box):
    """The Keys page contents (board + readout + assignment inspector)."""

    def __init__(self, controller, *, on_refresh_all: Callable[[], None]) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.set_margin_top(18)
        self.set_margin_bottom(24)
        self.set_margin_start(18)
        self.set_margin_end(18)
        self._controller = controller
        self._refresh_all_callback = on_refresh_all
        self._selected_key: int | None = None
        self._refreshing_layer = False
        self._key_history: list[str] = []
        self._key_event_count = 0
        self._build_keys_page()

    @property
    def board(self) -> KeyboardBoard:
        return self._board

    def set_readout_availability(self, available: bool, opened_paths: list[str]) -> None:
        """Explain under the board whether live keypress readout works."""
        from pathlib import Path

        if available:
            names = ", ".join(Path(p).name for p in opened_paths)
            hint = (
                f"Listening on {names} — press a key (try Fn+1) and see "
                "what it sends. Fn is resolved by the keyboard itself."
            )
        else:
            hint = "Live readout unavailable: no GK65 input device found."
        self._readout_hint.set_text(hint)

    def _build_keys_page(self) -> None:
        # No outer scroll: board stays put, the assignments list scrolls
        # in its own area under a fixed header (see below).

        # Header row: title/hint left, layer switch + compare right
        # (as in the reference mockup).  Board below, editor underneath.
        header_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        title_box.set_hexpand(True)
        title = Gtk.Label(label="Keys")
        title.set_xalign(0)
        title.add_css_class("title-2")
        title_box.append(title)
        hint = Gtk.Label(
            label="Click a key to edit its assignment, or choose a layer to view."
        )
        hint.set_xalign(0)
        hint.set_wrap(True)
        hint.add_css_class("dim-label")
        title_box.append(hint)
        header_row.append(title_box)

        self._base_layer_button = Gtk.ToggleButton(label="Base")
        self._base_layer_button.set_active(True)
        self._base_layer_button.set_valign(Gtk.Align.END)
        self._fn_layer_button = Gtk.ToggleButton(label="Fn")
        self._fn_layer_button.set_valign(Gtk.Align.END)
        self._fn_layer_button.set_group(self._base_layer_button)
        self._base_layer_button.connect(
            "toggled", self._on_layer_toggled, LAYER_BASE
        )
        self._fn_layer_button.connect("toggled", self._on_layer_toggled, LAYER_FN)
        layer_link = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        layer_link.add_css_class("linked")
        layer_link.set_valign(Gtk.Align.END)
        layer_link.append(self._base_layer_button)
        layer_link.append(self._fn_layer_button)
        header_row.append(layer_link)
        self._compare_button = Gtk.ToggleButton()
        self._compare_button.set_valign(Gtk.Align.END)
        self._compare_button.set_tooltip_text(
            "Show the other layer's assignment on each key"
        )
        compare_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        compare_box.append(icon_image("edit-copy-symbolic"))
        compare_box.append(Gtk.Label(label="Compare layers"))
        self._compare_button.set_child(compare_box)
        self._compare_button.connect("toggled", self._on_compare_toggled)
        header_row.append(self._compare_button)
        self._fn_layer_button.set_visible(self._controller.has_fn_layer)
        self.append(header_row)

        frame = Gtk.Frame()
        frame.add_css_class("card")
        frame.add_css_class("keyboard-frame")
        board_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)

        self._board = KeyboardBoard(self._controller, self._on_key_selected)
        board_box.append(self._board)

        # Live readout: what the keyboard itself just sent (the firmware
        # resolves Fn, so Fn+1 shows up here exactly as the host sees it).
        board_box.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        readout_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        readout_icon = icon_image("input-keyboard-symbolic")
        readout_row.append(readout_icon)
        readout_label = Gtk.Label(label="Last keypress:")
        readout_label.add_css_class("dim-label")
        readout_row.append(readout_label)
        self._last_key_label = Gtk.Label(label="—")
        self._last_key_label.add_css_class("title-3")
        readout_row.append(self._last_key_label)
        self._key_history_label = Gtk.Label(label="")
        self._key_history_label.set_xalign(1)
        self._key_history_label.set_hexpand(True)
        self._key_history_label.set_ellipsize(Pango.EllipsizeMode.END)
        self._key_history_label.add_css_class("dim-label")
        readout_row.append(self._key_history_label)
        self._readout_hint = Gtk.Label(label="")
        self._readout_hint.set_xalign(1)
        self._readout_hint.set_ellipsize(Pango.EllipsizeMode.END)
        self._readout_hint.add_css_class("dim-label")
        readout_row.append(self._readout_hint)
        board_box.append(readout_row)

        frame.set_child(board_box)
        self.append(frame)

        # One footer row: legend left, remap summary right.
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        footer.append(self._legend_item("legend-factory", "Factory"))
        footer.append(self._legend_item("legend-remapped", "Remapped"))
        footer.append(self._legend_item("legend-disabled", "Disabled"))
        self.append(footer)

        # Selected-key editor card, full width under the board.
        # (The assignments list lives in the sidebar now.)
        self.append(self._build_inspector_card())


    def _build_inspector_card(self) -> Gtk.Widget:
        """Selected-key editor card under the board (mockup layout):
        header row with status badge, Base/Fn assignment
        boxes side by side, and an info note on the right."""
        card = Gtk.Frame()
        card.add_css_class("card")
        card.add_css_class("keyboard-frame")
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        inner.set_margin_top(6)
        inner.set_margin_bottom(6)
        inner.set_margin_start(6)
        inner.set_margin_end(6)

        header_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self._inspector_title = Gtk.Label(label="No key selected")
        self._inspector_title.set_xalign(0)
        self._inspector_title.add_css_class("title-3")
        header_row.append(self._inspector_title)
        self._inspector_badge = Gtk.Label(label="")
        self._inspector_badge.add_css_class("status-badge")
        self._inspector_badge.set_valign(Gtk.Align.CENTER)
        self._inspector_badge.set_visible(False)
        header_row.append(self._inspector_badge)
        inner.append(header_row)

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
        inner.append(body)

        self._inspector_rows: dict[str, tuple] = {}
        for layer in (LAYER_BASE, LAYER_FN):
            column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            column.set_hexpand(True)
            header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            name_label = Gtk.Label(label=f"{LAYER_LABELS[layer]} assignment")
            name_label.set_xalign(0)
            name_label.add_css_class("dim-label")
            name_label.set_hexpand(True)
            header.append(name_label)
            reset_btn = icon_button("edit-undo-symbolic")
            reset_btn.add_css_class("flat")
            reset_btn.set_valign(Gtk.Align.CENTER)
            reset_btn.set_tooltip_text("Restore factory function for this layer")
            reset_btn.connect(
                "clicked", lambda _b, l=layer: self._inspector_reset(l)
            )
            header.append(reset_btn)
            disable_btn = icon_button("action-unavailable-symbolic")
            disable_btn.add_css_class("flat")
            disable_btn.set_valign(Gtk.Align.CENTER)
            disable_btn.set_tooltip_text("Disable this key on this layer")
            disable_btn.connect(
                "clicked", lambda _b, l=layer: self._inspector_disable(l)
            )
            header.append(disable_btn)
            column.append(header)

            # The assignment field itself is the button: clicking it
            # opens the chooser for this layer (no separate Change button).
            box = Gtk.Button()
            box.add_css_class("assignment-box")
            box.set_tooltip_text(
                f"Change the {LAYER_LABELS[layer]} assignment"
            )
            box.connect(
                "clicked",
                lambda _b, l=layer: self._inspector_change(l),
            )
            box_inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            box_inner.set_margin_top(6)
            box_inner.set_margin_bottom(6)
            box_inner.set_margin_start(10)
            box_inner.set_margin_end(10)
            keycap_label = Gtk.Label(label="—")
            keycap_label.add_css_class("mini-keycap")
            keycap_label.set_valign(Gtk.Align.CENTER)
            keycap_label.set_justify(Gtk.Justification.CENTER)
            box_inner.append(keycap_label)
            value_label = Gtk.Label(label="—")
            value_label.set_xalign(0)
            value_label.set_hexpand(True)
            value_label.set_ellipsize(Pango.EllipsizeMode.END)
            box_inner.append(value_label)
            box.set_child(box_inner)
            column.append(box)
            change_btn = box
            body.append(column)
            self._inspector_rows[layer] = (
                keycap_label,
                value_label,
                change_btn,
                reset_btn,
                disable_btn,
            )
            if layer == LAYER_FN:
                self._inspector_fn_box = column

        body.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        info_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        info_box.set_valign(Gtk.Align.START)
        info_box.set_size_request(220, -1)
        info_icon = icon_image("dialog-information-symbolic")
        info_icon.set_valign(Gtk.Align.START)
        info_box.append(info_icon)
        self._inspector_info_label = Gtk.Label(
            label="Click a key on the board to edit its assignment."
        )
        self._inspector_info_label.set_xalign(0)
        self._inspector_info_label.set_wrap(True)
        self._inspector_info_label.set_hexpand(True)
        info_box.append(self._inspector_info_label)
        body.append(info_box)

        card.set_child(inner)
        return card

    def _inspector_change(self, layer: str) -> None:
        if self._selected_key is not None:
            self._open_key_chooser(self._selected_key, layer)

    def _inspector_reset(self, layer: str) -> None:
        if self._selected_key is not None and self._controller.reset_key(
            self._selected_key, layer
        ):
            self._refresh_all_callback()

    def _inspector_disable(self, layer: str) -> None:
        if self._selected_key is not None and self._controller.disable_key(
            self._selected_key, layer
        ):
            self._refresh_all_callback()

    def refresh_inspector(self) -> None:
        if not hasattr(self, "_inspector_title"):
            return
        editable = self._controller.keyboard_ready() and not self._controller.active_layout_locked
        selected = self._selected_key
        keymap = self._controller.keymap
        self._inspector_fn_box.set_visible(self._controller.has_fn_layer)
        if selected is None:
            self._inspector_title.set_text("No key selected")
            self._inspector_badge.set_visible(False)
            self._inspector_info_label.set_text(
                "Click a key on the board to edit its assignment."
            )
        else:
            physical = self._controller.layout.get(selected)
            self._inspector_title.set_markup(
                "Selected key: <b>{}</b>".format(
                    GLib.markup_escape_text(physical.label, -1)
                )
            )
            current = keymap.binding(selected, self._controller.current_layer)
            modified_any = any(
                keymap.is_modified_key(selected, layer)
                for layer in self._controller.available_layers
            )
            if current.disabled:
                self._inspector_badge.set_text("Disabled")
                self._inspector_badge.remove_css_class("remapped-badge")
                self._inspector_badge.add_css_class("badge-disabled")
                self._inspector_badge.set_visible(True)
                self._inspector_info_label.set_text(
                    "This key is disabled on the current layer. "
                    "Click its assignment box to assign a function again."
                )
            elif modified_any:
                self._inspector_badge.set_text("Remapped")
                self._inspector_badge.remove_css_class("badge-disabled")
                self._inspector_badge.add_css_class("remapped-badge")
                self._inspector_badge.set_visible(True)
                self._inspector_info_label.set_text(
                    "This key has been remapped. "
                    "The undo icon restores that layer's factory function."
                )
            else:
                self._inspector_badge.set_visible(False)
                self._inspector_info_label.set_text(
                    "This key uses its factory assignment on both layers. "
                    "Click an assignment box to remap it."
                )
        for layer, (keycap_label, value_label, change_btn, reset_btn, disable_btn) in (
            self._inspector_rows.items()
        ):
            if selected is None:
                keycap_label.set_text("—")
                value_label.set_text("—")
                for button in (change_btn, reset_btn, disable_btn):
                    button.set_sensitive(False)
                continue
            binding = keymap.binding(selected, layer)
            if binding.disabled:
                keycap_label.set_text("Off")
                value_label.set_text("Disabled")
            else:
                keycap_label.set_text(
                    _board_target_label(
                        binding,
                        self._controller.function_short_label(binding.function)
                        if binding.function is not None and binding.function.is_macro
                        else None,
                    )
                )
                value_label.set_text(
                    self._controller.function_label(binding.function)
                )
            for button in (change_btn, reset_btn, disable_btn):
                button.set_sensitive(editable)

    def _legend_item(self, css_class: str, text: str) -> Gtk.Widget:
        item = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        swatch = Gtk.Box()
        swatch.set_size_request(12, 12)
        swatch.set_valign(Gtk.Align.CENTER)
        swatch.add_css_class("legend-swatch")
        swatch.add_css_class(css_class)
        item.append(swatch)
        label = Gtk.Label(label=text)
        label.add_css_class("dim-label")
        item.append(label)
        return item

    def _on_layer_toggled(
        self, button: Gtk.ToggleButton, layer: str
    ) -> None:
        if self._refreshing_layer or not button.get_active():
            return
        self._controller.set_layer(layer)

    def _on_compare_toggled(self, button: Gtk.ToggleButton) -> None:
        self._board.set_compare(button.get_active())

    def _fn_choices(self) -> tuple[KeyFunction, ...]:
        """Standard keys plus confirmed Fn hardware and observed media codes."""
        choices: list[KeyFunction] = [
            KeyFunction.standard(key.code) for key in iter_keys()
        ]
        seen = {(fn.type, fn.code) for fn in choices}
        for code in HARDWARE_FUNCTIONS:
            function = KeyFunction(FUNCTION_HARDWARE, code)
            if (function.type, function.code) not in seen:
                choices.append(function)
                seen.add((function.type, function.code))
        for code in sorted(MEDIA_FUNCTIONS):
            function = KeyFunction(FUNCTION_MEDIA, code)
            if (function.type, function.code) not in seen:
                choices.append(function)
        return tuple(choices)

    def _on_key_selected(self, matrix_index: int) -> None:
        """Select a key in the inspector (no modal dialog on click)."""
        self._selected_key = matrix_index
        self._board.set_highlight(matrix_index)
        self.refresh_inspector()

    def _open_key_chooser(self, matrix_index: int, layer: str) -> None:
        from ..key_chooser import KeyChooserDialog

        physical = self._controller.layout.get(matrix_index)
        binding = self._controller.keymap.binding(matrix_index, layer)
        chooser = KeyChooserDialog(
            physical_label=physical.label,
            current_keycode=binding.function,
            on_choice=lambda kind, value: self._apply_key_choice(
                matrix_index, kind, value, layer
            ),
            layer=layer,
            assignable_functions=self._fn_choices()
            if layer == LAYER_FN
            else None,
            macros=self._controller.macros.macros,
        )
        chooser.present(self)

    def _apply_key_choice(
        self,
        matrix_index: int,
        kind: str,
        keycode: object | None,
        layer: str,
    ) -> None:
        if kind == "reset":
            self._controller.reset_key(matrix_index, layer)
        elif kind == "disable":
            self._controller.disable_key(matrix_index, layer)
        elif kind == "key" and isinstance(keycode, int):
            self._controller.assign_key(matrix_index, keycode, layer)
        elif kind == "function" and isinstance(keycode, KeyFunction):
            self._controller.assign_key(matrix_index, keycode, layer)

    def refresh_layer_controls(self) -> None:
        self._refreshing_layer = True
        try:
            layer = self._controller.current_layer
            self._base_layer_button.set_active(layer == LAYER_BASE)
            self._fn_layer_button.set_active(layer == LAYER_FN)
            self._fn_layer_button.set_visible(self._controller.has_fn_layer)
            self._compare_button.set_sensitive(self._controller.has_fn_layer)
        finally:
            self._refreshing_layer = False

    def show_physical_key(self, name: str, value: int, code: int = 0) -> None:
        """Update the readout for one physical keypress (presses only)."""
        if value == 1:  # press (ignore here; repeats/releases not shown)
            self._key_event_count += 1
            self._last_key_label.set_text(name)
            if hasattr(self, "_readout_hint"):
                self._readout_hint.set_text(
                    f"{self._key_event_count} press(es) received · "
                    "Fn is resolved by the keyboard itself (Fn+1 arrives as F1)."
                )
            if not self._key_history or self._key_history[0] != name:
                self._key_history.insert(0, name)
                del self._key_history[6:]
                self._key_history_label.set_text(
                    "  ·  ".join(reversed(self._key_history))
                )
