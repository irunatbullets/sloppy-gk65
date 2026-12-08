"""Searchable key chooser dialog."""

from __future__ import annotations

from typing import Callable, Iterable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk  # noqa: E402

from ..keycodes import Keycode, keys_by_group  # noqa: E402
from ..model.keymap import (  # noqa: E402
    FUNCTION_HARDWARE,
    FUNCTION_MEDIA,
    LAYER_FN,
    KeyFunction,
)

ChoiceCallback = Callable[[str, object | None], None]

_ICON_BY_TYPE = {
    FUNCTION_HARDWARE: "preferences-system-symbolic",
    FUNCTION_MEDIA: "audio-headphones-symbolic",
}


def _standard_groups() -> dict[str, tuple[KeyFunction, ...]]:
    return {
        group: tuple(KeyFunction.standard(key.code) for key in keys)
        for group, keys in keys_by_group().items()
    }


class KeyChooserDialog(Adw.Dialog):
    """Modal chooser for assigning, disabling or restoring a key.

    By default the dialog lists standard virtual keys and reports integer
    codes.  Passing ``assignable_functions`` switches it to typed
    :class:`KeyFunction` choices, which the Fn layer uses to expose hardware
    and media functions alongside normal keys.
    """

    def __init__(
        self,
        physical_label: str,
        current_keycode: int | KeyFunction | None,
        on_choice: ChoiceCallback,
        *,
        layer: str = "base",
        assignable_functions: Iterable[KeyFunction] | None = None,
    ) -> None:
        super().__init__()
        self._on_choice = on_choice
        self._layer = layer
        self._typed = assignable_functions is not None
        self._current = (
            KeyFunction.standard(current_keycode)
            if isinstance(current_keycode, int)
            else current_keycode
        )
        self._function_rows: list[tuple[Adw.ActionRow, KeyFunction]] = []
        self._group_rows: list[tuple[Gtk.ListBoxRow, str]] = []
        self._all_rows: list[Gtk.ListBoxRow] = []

        if assignable_functions is None:
            self._grouped = _standard_groups()
        else:
            self._grouped = _group_functions(assignable_functions)

        layer_prefix = "Fn " if layer == LAYER_FN else ""
        self.set_title(f"Remap {layer_prefix}{physical_label}")
        self.set_content_width(540)
        self.set_content_height(640)

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        title = Adw.WindowTitle(
            title=f"Remap {layer_prefix}{physical_label}",
            subtitle=(
                "Choose the function this key should send on the Fn layer"
                if layer == LAYER_FN
                else "Choose the function this key should send"
            ),
        )
        header.set_title_widget(title)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda _button: self.close())
        header.pack_end(cancel)
        toolbar.add_top_bar(header)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        content.set_margin_top(12)
        content.set_margin_bottom(12)
        content.set_margin_start(12)
        content.set_margin_end(12)

        self._search = Gtk.SearchEntry()
        self._search.set_placeholder_text("Search keys…")
        self._search.set_hexpand(True)
        self._search.connect("search-changed", self._on_search_changed)
        content.append(self._search)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_vexpand(True)

        self._list = Gtk.ListBox()
        self._list.set_selection_mode(Gtk.SelectionMode.NONE)
        self._list.add_css_class("boxed-list")
        self._list.set_margin_top(2)
        self._list.set_margin_bottom(2)
        self._list.connect("row-activated", self._on_row_activated)
        scrolled.set_child(self._list)
        content.append(scrolled)

        self._build_options(physical_label)
        self._build_key_rows()

        toolbar.set_content(content)
        self.set_child(toolbar)

    # ------------------------------------------------------------------
    def _add_section(self, title: str) -> Gtk.ListBoxRow:
        row = Gtk.ListBoxRow()
        row.set_activatable(False)
        row.set_selectable(False)
        label = Gtk.Label(label=title)
        label.set_xalign(0)
        label.set_margin_start(12)
        label.set_margin_top(10)
        label.set_margin_bottom(4)
        label.add_css_class("heading")
        row.set_child(label)
        self._list.append(row)
        self._group_rows.append((row, title))
        self._all_rows.append(row)
        return row

    def _add_action_row(
        self,
        title: str,
        subtitle: str,
        *,
        icon_name: str | None = None,
        destructive: bool = False,
    ) -> Adw.ActionRow:
        row = Adw.ActionRow(title=title, subtitle=subtitle)
        # Adw.ActionRow defaults to non-activatable (unlike Gtk.ListBoxRow),
        # which would stop GtkListBox from emitting "row-activated" on click.
        row.set_activatable(True)
        if icon_name:
            icon = Gtk.Image.new_from_icon_name(icon_name)
            row.add_prefix(icon)
        if destructive:
            row.add_css_class("error")
        self._list.append(row)
        self._all_rows.append(row)
        return row

    def _build_options(self, physical_label: str) -> None:
        self._add_section("Actions")
        reset_label = (
            "Restore factory Fn function"
            if self._layer == LAYER_FN
            else "Restore factory function"
        )
        default_row = self._add_action_row(
            reset_label,
            f"Return {physical_label} to its factory assignment",
            icon_name="edit-undo-symbolic",
        )
        default_row.set_name("reset")
        disable_row = self._add_action_row(
            "Disable key",
            "The key will not send anything",
            icon_name="action-unavailable-symbolic",
            destructive=True,
        )
        disable_row.set_name("disable")

    def _function_subtitle(self, function: KeyFunction) -> str:
        if function.is_hardware:
            return f"Hardware function 0x{function.code:02X}"
        if function.is_media:
            return f"Media function 0x{function.code:02X}"
        return f"Virtual key 0x{function.code:02X}"

    def _build_key_rows(self) -> None:
        for group, functions in self._grouped.items():
            section = self._add_section(group)
            section.set_name(f"group:{group}")
            for function in functions:
                row = self._add_action_row(
                    function.label,
                    self._function_subtitle(function),
                    icon_name=_ICON_BY_TYPE.get(
                        function.type, "input-keyboard-symbolic"
                    ),
                )
                if self._current is not None and function == self._current:
                    check = Gtk.Image.new_from_icon_name("object-select-symbolic")
                    row.add_suffix(check)
                self._function_rows.append((row, function))
                self._all_rows.append(row)
                row.set_name(f"fn:{function.type}:{function.code}")

    def _on_search_changed(self, entry: Gtk.SearchEntry) -> None:
        query = entry.get_text().strip().casefold()
        visible: set[tuple[int, int]] = set()
        for row, function in self._function_rows:
            matches = (
                not query
                or query in function.label.casefold()
                or query in function.short_label.casefold()
                or query in f"0x{function.code:02x}"
                or query in str(function.code)
                or query in self._function_subtitle(function).casefold()
            )
            row.set_visible(matches)
            if matches:
                visible.add((function.type, function.code))

        for row, group in self._group_rows:
            if group == "Actions":
                row.set_visible(True)
                continue
            functions = self._grouped.get(group, ())
            row.set_visible(
                any((fn.type, fn.code) in visible for fn in functions)
            )

    def _on_row_activated(self, _list: Gtk.ListBox, row: Gtk.ListBoxRow) -> None:
        name = row.get_name()
        if name == "reset":
            self._choose("reset", None)
        elif name == "disable":
            self._choose("disable", None)
        elif name.startswith("fn:"):
            _, raw_type, raw_code = name.split(":", 2)
            self._choose(
                "function",
                KeyFunction(int(raw_type), int(raw_code)),
            )
        elif name.startswith("key:"):
            self._choose("key", int(name.split(":", 1)[1]))

    def _choose(self, kind: str, value: object | None) -> None:
        self._on_choice(kind, value)
        self.close()


def _group_functions(
    functions: Iterable[KeyFunction],
) -> dict[str, tuple[KeyFunction, ...]]:
    """Group typed functions for the chooser, preserving a stable order."""
    order = ["Letters", "Numbers", "Punctuation", "Function", "Control",
             "Navigation", "Modifiers", "Keypad", "Media functions",
             "Hardware functions", "Other functions"]
    grouped: dict[str, list[KeyFunction]] = {name: [] for name in order}
    standard_groups = {
        key.code: group for group, keys in keys_by_group().items() for key in keys
    }
    for function in functions:
        if function.is_standard:
            group = standard_groups.get(function.code, "Other functions")
        elif function.is_media:
            group = "Media functions"
        elif function.is_hardware:
            group = "Hardware functions"
        else:  # pragma: no cover - KeyFunction rejects unknown types
            group = "Other functions"
        grouped.setdefault(group, []).append(function)
    # De-duplicate while preserving insertion order.
    result: dict[str, tuple[KeyFunction, ...]] = {}
    for group in order:
        seen: set[tuple[int, int]] = set()
        unique: list[KeyFunction] = []
        for function in grouped.get(group, ()):
            key = (function.type, function.code)
            if key in seen:
                continue
            seen.add(key)
            unique.append(function)
        if unique:
            result[group] = tuple(unique)
    return result
