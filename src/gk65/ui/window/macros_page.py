"""Macros page: macro list sidebar + editor stack."""

from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")

from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from ..icons import icon_button, icon_image  # noqa: E402
from ..macro_editor import MacroEditor  # noqa: E402


class MacrosPage(Adw.Bin):
    """The Macros page: selectable macro list beside the step editor.

    Adw.NavigationSplitView is a final GType, so the split view is the
    Bin's child rather than the page class itself.
    """

    def __init__(self, controller, *, on_toast: Callable[[str, str], None]) -> None:
        super().__init__()
        self._controller = controller
        self._toast = on_toast
        self._selected_macro_id: str | None = None
        self._refreshing_macros = False
        self._build_macros_page()

    @property
    def editor(self) -> MacroEditor:
        return self._editor

    def _build_macros_page(self) -> None:
        split = Adw.NavigationSplitView()
        split.add_css_class("macro-split")
        split.set_min_sidebar_width(260)
        split.set_max_sidebar_width(340)

        # Sidebar --------------------------------------------------------
        sidebar_toolbar = Adw.ToolbarView()
        sidebar_toolbar.add_css_class("macro-sidebar")
        sidebar_header = Adw.HeaderBar()
        sidebar_header.set_title_widget(Adw.WindowTitle(title="Macros"))
        # Nested header (not the window titlebar): no minimize/maximize/close.
        sidebar_header.set_show_start_title_buttons(False)
        sidebar_header.set_show_end_title_buttons(False)
        new_button = icon_button("list-add-symbolic")
        new_button.set_tooltip_text("Create a macro")
        new_button.connect("clicked", self._on_new_macro)
        sidebar_header.pack_start(new_button)
        sidebar_toolbar.add_top_bar(sidebar_header)

        self._macro_list = Gtk.ListBox()
        self._macro_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._macro_list.add_css_class("navigation-sidebar")
        # Window-coloured background (see .macro-list in style.css):
        # the stock sidebar grey clashed with the rest of the app,
        # especially in the unfocused/backdrop state.
        self._macro_list.add_css_class("macro-list")
        self._macro_list.connect("row-selected", self._on_macro_selected)
        # Right-click a macro for a context menu (Delete for now).
        right_click = Gtk.GestureClick.new()
        right_click.set_button(3)
        right_click.connect("pressed", self._on_macro_list_right_click)
        self._macro_list.add_controller(right_click)

        self._macro_list_scrolled = Gtk.ScrolledWindow()
        self._macro_list_scrolled.add_css_class("macro-list-scroller")
        self._macro_list_scrolled.set_policy(
            Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC
        )
        self._macro_list_scrolled.set_vexpand(True)
        self._macro_list_scrolled.set_child(self._macro_list)
        sidebar_toolbar.set_content(self._macro_list_scrolled)

        self._macro_sidebar_page = Adw.NavigationPage(
            title="Macros", child=sidebar_toolbar
        )
        split.set_sidebar(self._macro_sidebar_page)

        # Content --------------------------------------------------------
        self._content_title = Adw.WindowTitle(title="Select a Macro")
        content_toolbar = Adw.ToolbarView()
        content_header = Adw.HeaderBar()
        content_header.set_title_widget(self._content_title)
        # Nested header (not the window titlebar): no minimize/maximize/close.
        content_header.set_show_start_title_buttons(False)
        content_header.set_show_end_title_buttons(False)
        content_toolbar.add_top_bar(content_header)

        self._macro_stack = Gtk.Stack()
        self._macro_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)

        # Manual empty state (not Adw.StatusPage) so the icon comes from
        # our bundled SVGs rather than the system icon theme.
        empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        empty.set_valign(Gtk.Align.CENTER)
        empty.set_halign(Gtk.Align.CENTER)
        empty_icon = icon_image("document-edit-symbolic", pixel_size=64)
        empty_icon.set_halign(Gtk.Align.CENTER)
        empty.append(empty_icon)
        empty_title = Gtk.Label(label="No Macro Selected")
        empty_title.set_halign(Gtk.Align.CENTER)
        empty_title.add_css_class("title-1")
        empty.append(empty_title)
        empty_desc = Gtk.Label(
            label="Create a macro to record a sequence of key presses and delays."
        )
        empty_desc.set_halign(Gtk.Align.CENTER)
        empty_desc.add_css_class("dim-label")
        empty.append(empty_desc)
        empty_button = Gtk.Button(label="New Macro")
        empty_button.add_css_class("pill")
        empty_button.add_css_class("suggested-action")
        empty_button.set_halign(Gtk.Align.CENTER)
        empty_button.connect("clicked", self._on_new_macro)
        empty.append(empty_button)
        self._macro_stack.add_named(empty, "empty")

        self._editor = MacroEditor(
            self._controller,
            on_delete=self._confirm_delete_macro,
            on_toast=self._toast,
        )
        self._macro_stack.add_named(self._editor, "editor")
        self._macro_stack.set_visible_child_name("empty")

        content_toolbar.set_content(self._macro_stack)
        content_page = Adw.NavigationPage(title="Macro", child=content_toolbar)
        split.set_content(content_page)
        self.set_child(split)

    def refresh(self) -> None:
        macros = self._controller.macros.macros
        previous = self._selected_macro_id

        self._refreshing_macros = True
        try:
            child = self._macro_list.get_first_child()
            while child is not None:
                following = child.get_next_sibling()
                self._macro_list.remove(child)
                child = following

            selected_row: Gtk.ListBoxRow | None = None
            for macro in macros:
                row = Adw.ActionRow(title=macro.name, subtitle=macro.summary)
                row.add_prefix(icon_image("document-edit-symbolic"))
                row.set_name(macro.id)
                self._macro_list.append(row)
                if macro.id == previous:
                    selected_row = row

            if selected_row is None and macros:
                selected_row = self._macro_list.get_row_at_index(0)
            if selected_row is not None:
                self._macro_list.select_row(selected_row)
                self._selected_macro_id = selected_row.get_name()
            else:
                self._selected_macro_id = None
        finally:
            self._refreshing_macros = False

        self._sync_content()

    def _sync_content(self) -> None:
        macro = (
            self._controller.get_macro(self._selected_macro_id)
            if self._selected_macro_id
            else None
        )
        if macro is None:
            self._macro_stack.set_visible_child_name("empty")
            self._content_title.set_title("Select a Macro")
            self._content_title.set_subtitle("")
            self._editor.set_macro(None)
            return
        self._content_title.set_title(macro.name)
        self._content_title.set_subtitle(macro.summary)
        self._editor.set_macro(macro.id)
        self._macro_stack.set_visible_child_name("editor")

    def _on_new_macro(self, _button: Gtk.Button) -> None:
        macro = self._controller.create_macro()
        if macro is not None:
            self._selected_macro_id = macro.id
            self.refresh()
            self._toast(f"Created {macro.name}")

    def _on_macro_selected(
        self, _list: Gtk.ListBox, row: Gtk.ListBoxRow | None
    ) -> None:
        if self._refreshing_macros:
            return
        self._selected_macro_id = row.get_name() if row is not None else None
        self._sync_content()

    def _on_macro_list_right_click(
        self, _gesture: Gtk.GestureClick, _n_press: int, x: float, y: float
    ) -> None:
        """Right-click a macro row: select it and pop up its context menu."""
        row = self._macro_list.get_row_at_y(int(y))
        macro_id = row.get_name() if row is not None else None
        if macro_id is None:
            return
        self._macro_list.select_row(row)
        menu = Gio.Menu()
        item = Gio.MenuItem.new("Delete Macro", None)
        item.set_action_and_target_value(
            "win.macro-delete", GLib.Variant.new_string(macro_id)
        )
        # Red like the editor's destructive Delete Macro button.
        item.set_attribute_value(
            "destructive-action", GLib.Variant.new_boolean(True)
        )
        menu.append_item(item)
        popover = Gtk.PopoverMenu.new_from_model(menu)
        popover.set_parent(self._macro_list)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        popover.set_pointing_to(rect)
        self._macro_popover = popover  # keep alive while visible
        popover.popup()

    def _confirm_delete_macro(self, macro_id: str) -> None:
        macro = self._controller.get_macro(macro_id)
        if macro is None:
            return
        dialog = Adw.AlertDialog(
            heading=f"Delete “{macro.name}”?",
            body="This removes the macro from the saved profile and the simulated device.",
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("delete", "Delete")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_close_response("cancel")
        dialog.set_default_response("cancel")

        def on_response(_dialog: Adw.AlertDialog, response: str) -> None:
            if response == "delete":
                self._controller.delete_macro(macro_id)
                self._toast(f"Deleted {macro.name}")

        dialog.connect("response", on_response)
        dialog.present(self)
