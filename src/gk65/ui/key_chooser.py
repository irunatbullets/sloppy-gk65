"""Searchable key chooser dialog."""

from __future__ import annotations

from typing import Callable, Iterable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk  # noqa: E402
from .icons import icon_button, icon_image  # noqa: E402

from ..keycodes import Keycode, keys_by_group  # noqa: E402
from ..model.keymap import (  # noqa: E402
    FUNCTION_HARDWARE,
    FUNCTION_MEDIA,
    LAYER_FN,
    MACRO_TYPE_BY_LOOP,
    KeyFunction,
)
from ..model.macro import Macro  # noqa: E402

ChoiceCallback = Callable[[str, object | None], None]

_ICON_BY_TYPE = {
    FUNCTION_HARDWARE: "preferences-system-symbolic",
    FUNCTION_MEDIA: "audio-headphones-symbolic",
}
_MACRO_ICON = "media-playlist-repeat-symbolic"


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
        macros: Iterable[Macro] | None = None,
        with_modifiers: bool = False,
    ) -> None:
        super().__init__()
        self._on_choice = on_choice
        self._layer = layer
        self._with_modifiers = with_modifiers
        self._selected_modifiers: tuple[int, ...] = ()
        self._modifier_buttons: dict[int, Gtk.ToggleButton] = {}
        self._typed = assignable_functions is not None
        self._current = (
            KeyFunction.standard(current_keycode)
            if isinstance(current_keycode, int)
            else current_keycode
        )
        self._function_rows: list[tuple[Adw.ActionRow, KeyFunction]] = []
        self._group_rows: list[tuple[Gtk.ListBoxRow, str]] = []
        self._all_rows: list[Gtk.ListBoxRow] = []
        self._macro_names: dict[tuple[int, int], str] = {}
        self._macro_meta: dict[tuple[int, int], str] = {}

        if assignable_functions is None:
            self._grouped = _standard_groups()
        else:
            self._grouped = _group_functions(assignable_functions)
        self._add_macros(tuple(macros or ()))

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
        self._search.add_css_class("pill")
        self._search.set_placeholder_text("Search keys…")
        self._search.set_hexpand(True)
        self._search.connect("search-changed", self._on_search_changed)
        content.append(self._search)

        if with_modifiers:
            # Modifier chips for macro combo steps (e.g. Ctrl+C): toggled
            # modifiers are reported with the chosen standard key.
            modifiers_row = Gtk.Box(
                orientation=Gtk.Orientation.HORIZONTAL, spacing=6
            )
            hold_label = Gtk.Label(label="Hold:")
            hold_label.add_css_class("dim-label")
            modifiers_row.append(hold_label)
            for vk_code, mod_label in (
                (0x11, "Ctrl"),
                (0x10, "Shift"),
                (0x12, "Alt"),
                (0x5B, "Win"),
            ):
                toggle = Gtk.ToggleButton(label=mod_label)
                toggle.add_css_class("pill")
                toggle.connect("toggled", self._on_modifier_toggled)
                self._modifier_buttons[vk_code] = toggle
                modifiers_row.append(toggle)
            content.append(modifiers_row)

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
        # Focus the search entry when the dialog appears: without this,
        # typing goes to the list's own typeahead after the first jump
        # and the entry stops filtering (the "search worked once" bug).
        self.connect("map", lambda *_args: self._search.grab_focus())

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
            icon = icon_image(icon_name)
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

    def _add_macros(self, macros: tuple[Macro, ...]) -> None:
        """Expose macros as bindable functions (slot = 1-based upload id)."""
        functions: list[KeyFunction] = []
        for slot, macro in enumerate(macros, start=1):
            variant = MACRO_TYPE_BY_LOOP.get(macro.loop_mode, 0xF0)
            # Variant 0xF3 (specific cycle times) carries the cycle
            # count in the function's flags/top byte; clamp to the
            # single byte the firmware record holds.
            flags = (
                min(max(macro.loop_count, 1), 255) if variant == 0xF3 else 0
            )
            function = KeyFunction(variant, slot, flags)
            self._macro_names[(function.type, function.code)] = macro.name
            self._macro_meta[(function.type, function.code)] = macro.loop_label
            functions.append(function)
        if functions:
            self._grouped["Macros"] = tuple(functions)

    def _function_subtitle(self, function: KeyFunction) -> str:
        if function.is_macro:
            mode = self._macro_meta.get((function.type, function.code), "")
            return f"Macro · {mode}" if mode else "Macro"
        if function.is_hardware:
            return f"Hardware function 0x{function.code:02X}"
        if function.is_media:
            return f"Media function 0x{function.code:02X}"
        return f"Virtual key 0x{function.code:02X}"

    def _function_title(self, function: KeyFunction) -> str:
        return self._macro_names.get(
            (function.type, function.code), function.label
        )

    def _build_key_rows(self) -> None:
        for group, functions in self._grouped.items():
            section = self._add_section(group)
            section.set_name(f"group:{group}")
            for function in functions:
                icon_name = (
                    _MACRO_ICON
                    if function.is_macro
                    else _ICON_BY_TYPE.get(function.type, "input-keyboard-symbolic")
                )
                row = self._add_action_row(
                    self._function_title(function),
                    self._function_subtitle(function),
                    icon_name=icon_name,
                )
                if self._current is not None and function == self._current:
                    check = icon_image("object-select-symbolic")
                    row.add_suffix(check)
                self._function_rows.append((row, function))
                self._all_rows.append(row)
                row.set_name(f"fn:{function.type}:{function.code}")

    def _on_search_changed(self, entry: Gtk.SearchEntry) -> None:
        query = entry.get_text().strip().casefold()
        visible: set[tuple[int, int]] = set()
        for row, function in self._function_rows:
            name = self._macro_names.get((function.type, function.code), "")
            matches = (
                not query
                or query in name.casefold()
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

    def _on_modifier_toggled(self, _button: Gtk.ToggleButton) -> None:
        self._selected_modifiers = tuple(
            vk_code
            for vk_code, toggle in self._modifier_buttons.items()
            if toggle.get_active()
        )

    def _choose(self, kind: str, value: object | None) -> None:
        if (
            self._with_modifiers
            and kind == "function"
            and isinstance(value, KeyFunction)
            and value.is_standard
        ):
            kind, value = "key", (value.code, self._selected_modifiers)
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
