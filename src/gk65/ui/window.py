"""Main application window and its top-level views."""

from __future__ import annotations

import os

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Pango", "1.0")

from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402
from .icons import icon_button, icon_image, set_widget_icon  # noqa: E402

from ..appinfo import __version__  # noqa: E402
from ..application import AppController, ChangeEvent  # noqa: E402
from ..keycodes import iter_keys  # noqa: E402
from ..model.keymap import (  # noqa: E402
    FUNCTION_HARDWARE,
    FUNCTION_MEDIA,
    HARDWARE_FUNCTIONS,
    LAYER_BASE,
    LAYER_FN,
    LAYER_LABELS,
    MEDIA_FUNCTIONS,
    KeyFunction,
)
from pathlib import Path  # noqa: E402

from ..input_monitor import InputMonitor  # noqa: E402
from ..storage import default_layouts_path, default_log_path  # noqa: E402
from .keyboard_view import KeyboardBoard, _board_target_label  # noqa: E402
from .lighting_page import LightingPage  # noqa: E402
from .macro_editor import MacroEditor  # noqa: E402

_STATUS_ICONS = {
    "info": "dialog-information-symbolic",
    "success": "object-select-symbolic",
    "warning": "dialog-warning-symbolic",
    "error": "dialog-error-symbolic",
}


class MainWindow(Adw.ApplicationWindow):
    """The GK65 configuration window."""

    def __init__(self, application: Adw.Application, controller: AppController) -> None:
        super().__init__(application=application, title="GK65")
        self._controller = controller
        self._selected_macro_id: str | None = None
        self._selected_key: int | None = None
        self._refreshing_macros = False
        self._refreshing_layer = False
        self._refreshing_profile = False
        self._last_toast: str | None = None

        self.set_default_size(1_280, 900)
        # Minimum size keeps the stacked keys page (board on top,
        # assignments/editor below) from clipping its lower panels.
        self.set_size_request(1_080, 820)

        self._toast_overlay = Adw.ToastOverlay()
        self._toolbar = Adw.ToolbarView()
        self._toast_overlay.set_child(self._toolbar)

        self._view_stack = Adw.ViewStack()
        self._view_stack.set_vexpand(True)
        self._view_stack.set_hexpand(True)

        self._build_header()
        self._build_banner()
        self._build_status_bar()
        self._build_keys_page()
        self._build_macros_page()
        self._build_lighting_page()
        self._build_settings_page()
        self._build_shell()

        self._view_stack.set_visible_child_name("keys")
        self.set_content(self._toast_overlay)

        self._build_actions()
        self._unsubscribe = self._controller.subscribe(self._on_change)

        # Connecting is a mock-only operation; it never touches hardware.
        if not self._controller.connected:
            self._controller.connect()
        self._refresh_all()
        self._key_history: list[str] = []
        self._input_monitor = InputMonitor(self._on_physical_key)
        opened = self._input_monitor.start()
        self._key_event_count = 0
        if hasattr(self, "_readout_hint"):
            if opened:
                names = ", ".join(
                    Path(p).name for p in self._input_monitor.opened_paths
                )
                self._readout_hint.set_text(
                    f"Listening on {names} — press a key (try Fn+1) and see "
                    "what it sends. Fn is resolved by the keyboard itself."
                )
            else:
                self._readout_hint.set_text(
                    "Live readout unavailable: no GK65 input device found."
                )
        self._setup_hotplug_monitor()
        self.connect("destroy", self._on_window_destroy)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def _build_header(self) -> None:
        # Main-pane header (installed into the split view's content pane
        # in _build_shell, aligned with the sidebar's own header cell).
        header = Adw.HeaderBar()
        self._main_header = header
        # Left-aligned app title (packed at start, not as the centred
        # title widget): a single "GK65" wordmark at the top-left,
        # in line with the sidebar nav below.  An empty title widget
        # suppresses the header bar's automatic centred window title,
        # which would otherwise duplicate the wordmark in the middle.
        self._header_title = Adw.WindowTitle(title="GK65", subtitle="")
        header.set_title_widget(Gtk.Label(label=""))
        header.pack_start(self._header_title)

        # Connection status at the right of the header (dot + text),
        # packed first so it sits just left of the Send cluster.
        status_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        status_box.set_valign(Gtk.Align.CENTER)
        self._conn_dot = Gtk.Label(label="●")
        status_box.append(self._conn_dot)
        self._conn_label = Gtk.Label(label="Not connected")
        status_box.append(self._conn_label)
        header.pack_end(status_box)

        self._apply_button = Gtk.Button(label="Send Layout to Keyboard")
        self._apply_button.add_css_class("suggested-action")
        self._apply_button.add_css_class("send-button")
        self._apply_button.set_tooltip_text(
            "Save the selected local profile and send it to the keyboard "
            "(hardware writes require explicit approval; read-back is not supported)"
        )
        self._apply_button.connect("clicked", self._on_apply)
        header.pack_end(self._apply_button)

        self._undo_button = icon_button("edit-undo-symbolic")
        self._undo_button.add_css_class("flat")
        self._undo_button.set_tooltip_text("Undo (Ctrl+Z)")
        self._undo_button.connect("clicked", self._on_undo)
        header.pack_end(self._undo_button)

        self._redo_button = icon_button("edit-redo-symbolic")
        self._redo_button.add_css_class("flat")
        self._redo_button.set_tooltip_text("Redo (Ctrl+Shift+Z)")
        self._redo_button.connect("clicked", self._on_redo)
        header.pack_end(self._redo_button)

        menu_button = Gtk.MenuButton()
        menu_button.set_child(icon_image("open-menu-symbolic"))
        menu_button.set_tooltip_text("Main menu")
        menu = Gio.Menu()
        menu.append("Connect", "win.connect")
        menu.append("Disconnect", "win.disconnect")
        menu.append("Read from Keyboard", "win.read-device")
        menu.append("Send Layout to Keyboard", "win.apply")
        menu.append("Reset All Remaps", "win.reset-remaps")
        menu.append("About GK65", "win.about")
        menu_button.set_menu_model(menu)
        header.pack_end(menu_button)

    def _build_banner(self) -> None:
        # Created here, installed into the content pane's toolbar in
        # _build_shell so it only spans the main pane, not the sidebar.
        self._banner = Adw.Banner(title="Please plug in your keyboard")
        self._banner.connect("button-clicked", self._on_banner_button)

    def _on_banner_button(self, *_args) -> None:
        if not self._keyboard_ready():
            from ..transport import gk65_config_permission_problem

            if gk65_config_permission_problem():
                self._show_permission_fix()
            else:
                self._reconnect_device()
        else:
            self._on_new_layout(None)

    def _show_permission_fix(self) -> None:
        """First-run help: install the one-time udev rule via terminal."""
        from ..transport import UDEV_SETUP_COMMAND

        dialog = Adw.AlertDialog(
            heading="Allow the app to talk to your keyboard",
            body=(
                "Linux blocks the keyboard's configuration channel by "
                "default. Run this once in a terminal, enter your "
                "password when asked, then replug the keyboard:"
            ),
        )
        command_label = Gtk.Label(label=UDEV_SETUP_COMMAND)
        command_label.set_xalign(0)
        command_label.set_wrap(True)
        command_label.set_selectable(True)
        command_label.add_css_class("monospace")
        dialog.set_extra_child(command_label)
        dialog.add_response("close", "Close")
        dialog.add_response("copy", "Copy Command")
        dialog.set_response_appearance("copy", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("close")
        dialog.set_close_response("close")

        def on_response(_dialog: Adw.AlertDialog, response: str) -> None:
            if response == "copy":
                display = Gdk.Display.get_default()
                if display is not None:
                    display.get_clipboard().set_text(UDEV_SETUP_COMMAND)
                    self._toast("Command copied - paste it in a terminal")

        dialog.connect("response", on_response)
        dialog.present(self)

    def _keyboard_ready(self) -> bool:
        explicit_mock = os.environ.get("GK65_BACKEND", "").strip().lower() == "mock"
        return self._controller.connected and (
            not self._controller.is_mock or explicit_mock
        )

    def _reconnect_device(self) -> None:
        """Close and reopen the device, e.g. after the keyboard was plugged in."""
        if self._controller.connected:
            self._controller.disconnect()
        try:
            connected = self._controller.connect()
        except Exception:
            connected = False
        self._toast(
            "Keyboard connected" if connected else "Keyboard not found - is it plugged in?",
            "info" if connected else "error",
        )
        self._refresh_all()

    def _setup_hotplug_monitor(self) -> None:
        """Watch /sys/class/hidraw so plugging the keyboard updates the UI."""
        self._hidraw_monitor = None
        if (
            self._controller.is_mock
            and os.environ.get("GK65_BACKEND", "").strip().lower() == "mock"
        ):
            return
        try:
            directory = Gio.File.new_for_path("/sys/class/hidraw")
            monitor = directory.monitor_directory(
                Gio.FileMonitorFlags.NONE, None
            )
        except Exception:
            return
        monitor.connect("changed", self._on_hidraw_changed)
        self._hidraw_monitor = monitor

    def _on_hidraw_changed(self, _monitor, _file, _other, event_type) -> None:
        if event_type in (
            Gio.FileMonitorEvent.CREATED,
            Gio.FileMonitorEvent.DELETED,
            Gio.FileMonitorEvent.MOVED_IN,
            Gio.FileMonitorEvent.MOVED_OUT,
        ):
            self._sync_device_presence()

    def _sync_device_presence(self) -> None:
        if self._hidraw_monitor is None:
            return
        from ..transport import enumerate_devices

        try:
            present = bool(enumerate_devices())
        except Exception:
            present = False
        if present and not self._controller.connected:
            self._controller.connect()
        elif present and self._controller.connected:
            pass
        elif not present and self._controller.connected:
            if not self._controller.is_mock:
                self._controller.disconnect()
        self._refresh_all()

    def _on_physical_key(self, name: str, value: int, code: int = 0) -> None:
        """Worker-thread callback from the input monitor; marshal to GTK."""
        GLib.idle_add(self._show_physical_key, name, value, code)

    def _show_physical_key(self, name: str, value: int, code: int = 0) -> bool:
        # Macro recording taps the same passive stream: while the
        # macro editor is recording, events also become macro steps.
        editor = getattr(self, "_editor", None)
        if editor is not None and editor.is_recording:
            editor.record_event(code, value)
        if value == 1:  # press (ignore here; repeats/releases not shown)
            self._key_event_count = getattr(self, "_key_event_count", 0) + 1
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
        return False

    def _on_window_destroy(self, _widget) -> None:
        editor = getattr(self, "_editor", None)
        if editor is not None:
            editor.stop_recording()
        monitor = getattr(self, "_input_monitor", None)
        if monitor is not None:
            monitor.stop()
        if getattr(self, "_hidraw_monitor", None) is not None:
            self._hidraw_monitor.cancel()
            self._hidraw_monitor = None
        try:
            self._unsubscribe()
        except Exception:
            pass

    def _build_profile_dropdown(self) -> Gtk.Widget:
        """Profile dropdown for the sidebar header cell (split view)."""
        self._layout_model = Gtk.StringList()
        self._layout_dropdown = Gtk.DropDown(model=self._layout_model)
        self._layout_dropdown.set_hexpand(True)
        self._layout_dropdown.set_tooltip_text(
            "The local profile being edited; every change is saved to it"
        )
        self._layout_dropdown.connect("notify::selected", self._on_layout_selected)
        return self._layout_dropdown

    def _build_profile_actions(self) -> Gtk.Widget:
        """Profile action buttons + summary badge under the dropdown."""
        bar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        bar.add_css_class("profile-bar")
        bar.set_margin_top(8)
        bar.set_margin_bottom(2)
        bar.set_margin_start(12)
        bar.set_margin_end(12)
        self._profile_actions_box = bar

        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        add_btn = icon_button("list-add-symbolic")
        add_btn.set_tooltip_text("Create a new profile")
        add_btn.connect("clicked", self._on_new_layout)
        add_btn.set_hexpand(True)
        buttons.append(add_btn)

        self._delete_layout_btn = icon_button(
            "user-trash-symbolic"
        )
        self._delete_layout_btn.set_tooltip_text("Delete the current profile")
        self._delete_layout_btn.connect("clicked", self._on_delete_layout)
        self._delete_layout_btn.set_hexpand(True)
        buttons.append(self._delete_layout_btn)

        rename_btn = icon_button("document-edit-symbolic")
        rename_btn.add_css_class("flat")
        rename_btn.set_tooltip_text("Rename profile")
        rename_btn.connect("clicked", self._on_rename_layout)
        rename_btn.set_hexpand(True)
        buttons.append(rename_btn)
        self._rename_layout_btn = rename_btn

        copy_btn = icon_button("edit-copy-symbolic")
        copy_btn.add_css_class("flat")
        copy_btn.set_tooltip_text("Duplicate profile")
        copy_btn.connect("clicked", self._on_duplicate_layout)
        copy_btn.set_hexpand(True)
        buttons.append(copy_btn)
        self._duplicate_layout_btn = copy_btn

        reset_layout_btn = icon_button("view-refresh-symbolic")
        reset_layout_btn.add_css_class("flat")
        reset_layout_btn.set_tooltip_text("Reset profile to factory assignments")
        reset_layout_btn.connect("clicked", self._on_reset_layout)
        reset_layout_btn.set_hexpand(True)
        buttons.append(reset_layout_btn)
        self._reset_layout_btn = reset_layout_btn
        bar.append(buttons)

        return bar

    def _build_shell(self) -> None:
        # GNOME split view: sidebar pane (profile dropdown in its own
        # header cell, actions + navigation below) beside the main pane
        # (page-title header, banner, view stack).  The two header cells
        # align on one row, so the column division reads deliberately
        # instead of slicing through a single header bar.
        sidebar_toolbar = Adw.ToolbarView()
        sidebar_header = Adw.HeaderBar()
        sidebar_header.set_show_start_title_buttons(False)
        sidebar_header.set_show_end_title_buttons(False)
        sidebar_header.set_title_widget(self._build_profile_dropdown())
        sidebar_toolbar.add_top_bar(sidebar_header)

        sidebar_content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        sidebar_content.add_css_class("app-sidebar")
        sidebar_content.append(self._build_profile_actions())
        profile_sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        profile_sep.set_margin_start(12)
        profile_sep.set_margin_end(12)
        profile_sep.set_margin_top(4)
        profile_sep.set_margin_bottom(4)
        sidebar_content.append(profile_sep)

        self._nav_list = Gtk.ListBox()
        self._nav_list.set_vexpand(True)
        self._nav_list.add_css_class("navigation-sidebar")
        self._nav_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._nav_list.connect("row-selected", self._on_nav_selected)
        for name, label, icon in (
            ("keys", "Keys", "input-keyboard-symbolic"),
            ("macros", "Macros", "document-edit-symbolic"),
            ("lighting", "Lighting", "display-brightness-symbolic"),
            ("settings", "Settings", "emblem-system-symbolic"),
        ):
            row = Gtk.ListBoxRow()
            row.set_name(name)
            content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            content.set_margin_top(10)
            content.set_margin_bottom(10)
            content.set_margin_start(12)
            content.set_margin_end(12)
            content.append(icon_image(icon))
            content.append(Gtk.Label(label=label, xalign=0))
            row.set_child(content)
            self._nav_list.append(row)
        sidebar_content.append(self._nav_list)
        sidebar_toolbar.set_content(sidebar_content)
        sidebar_page = Adw.NavigationPage(title="Navigation", child=sidebar_toolbar)

        content_toolbar = Adw.ToolbarView()
        content_toolbar.add_top_bar(self._main_header)
        content_toolbar.add_top_bar(self._banner)
        content_toolbar.set_content(self._view_stack)
        content_page = Adw.NavigationPage(title="GK65", child=content_toolbar)

        split = Adw.NavigationSplitView()
        split.set_min_sidebar_width(240)
        split.set_max_sidebar_width(300)
        split.set_sidebar(sidebar_page)
        split.set_content(content_page)
        self._toolbar.set_content(split)
        self._nav_list.select_row(self._nav_list.get_row_at_index(0))

    def _on_nav_selected(
        self, _list: Gtk.ListBox, row: Gtk.ListBoxRow | None
    ) -> None:
        if row is None:
            return
        self._view_stack.set_visible_child_name(row.get_name())

    def _build_status_bar(self) -> None:
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        bar.add_css_class("status-bar")
        bar.set_margin_top(4)
        bar.set_margin_bottom(4)
        bar.set_margin_start(12)
        bar.set_margin_end(12)

        self._status_icon = icon_image("dialog-information-symbolic")
        bar.append(self._status_icon)

        self._status_label = Gtk.Label(label="Ready")
        self._status_label.set_xalign(0)
        self._status_label.set_hexpand(True)
        self._status_label.set_ellipsize(Pango.EllipsizeMode.END)
        bar.append(self._status_label)

        # Remap count (mockup's "5 remaps · 3 on Fn"): clicking it opens
        # a popover with the assignments list, instead of a permanent
        # list taking sidebar/main space.
        self._remaps_button = Gtk.Button(label="0 remaps")
        self._remaps_button.add_css_class("flat")
        self._remaps_button.set_tooltip_text("Show remapped keys")
        self._remaps_button.connect("clicked", self._on_remaps_button)
        bar.append(self._remaps_button)

        popover_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        popover_box.set_size_request(340, -1)
        popover_title = Gtk.Label(label="Current assignments")
        popover_title.set_xalign(0)
        popover_title.add_css_class("heading")
        popover_box.append(popover_title)
        popover_desc = Gtk.Label(
            label="Every key that differs from the factory layout, by layer."
        )
        popover_desc.set_xalign(0)
        popover_desc.set_wrap(True)
        popover_desc.add_css_class("dim-label")
        popover_box.append(popover_desc)
        self._assignments_list = Gtk.ListBox()
        self._assignments_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self._assignments_list.add_css_class("boxed-list")
        self._assignment_rows: list[Gtk.Widget] = []
        assignments_scroll = Gtk.ScrolledWindow()
        assignments_scroll.set_policy(
            Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC
        )
        assignments_scroll.set_propagate_natural_height(True)
        assignments_scroll.set_max_content_height(280)
        assignments_scroll.set_child(self._assignments_list)
        popover_box.append(assignments_scroll)
        self._reset_button = Gtk.Button(label="Reset All Remaps")
        self._reset_button.add_css_class("flat")
        self._reset_button.set_halign(Gtk.Align.START)
        self._reset_button.connect("clicked", self._on_reset_remaps)
        popover_box.append(self._reset_button)

        self._remaps_popover = Gtk.Popover()
        self._remaps_popover.set_parent(self._remaps_button)
        self._remaps_popover.set_position(Gtk.PositionType.TOP)
        self._remaps_popover.set_child(popover_box)

        self._toolbar.add_bottom_bar(bar)

    def _on_remaps_button(self, _button: Gtk.Button) -> None:
        self._remaps_popover.popup()

    def _build_keys_page(self) -> None:
        # No outer scroll: board stays put, the assignments list scrolls
        # in its own area under a fixed header (see below).
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(18)
        box.set_margin_bottom(24)
        box.set_margin_start(18)
        box.set_margin_end(18)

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
        box.append(header_row)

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
        box.append(frame)

        # One footer row: legend left, remap summary right.
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        footer.append(self._legend_item("legend-factory", "Factory"))
        footer.append(self._legend_item("legend-remapped", "Remapped"))
        footer.append(self._legend_item("legend-disabled", "Disabled"))
        box.append(footer)

        # Selected-key editor card, full width under the board.
        # (The assignments list lives in the sidebar now.)
        box.append(self._build_inspector_card())

        self._keys_page = box
        self._view_stack.add_titled(box, "keys", "Keyboard").set_icon_name(
            "input-keyboard-symbolic"
        )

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
            self._refresh_all()

    def _inspector_disable(self, layer: str) -> None:
        if self._selected_key is not None and self._controller.disable_key(
            self._selected_key, layer
        ):
            self._refresh_all()

    def _refresh_inspector(self) -> None:
        if not hasattr(self, "_inspector_title"):
            return
        editable = self._keyboard_ready() and not self._controller.active_layout_locked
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

        self._macros_page = split
        self._view_stack.add_titled(split, "macros", "Macros").set_icon_name(
            "document-edit-symbolic"
        )

    def _build_lighting_page(self) -> None:
        page = LightingPage(self._controller, on_toast=self._toast)
        self._lighting_page = page
        self._view_stack.add_titled(page, "lighting", "Lighting").set_icon_name(
            "display-brightness-symbolic"
        )

    def _build_settings_page(self) -> None:
        page = Adw.PreferencesPage()
        self._settings_page = page

        device_group = Adw.PreferencesGroup(title="Device")
        self._settings_device_row = Adw.ActionRow(
            title="Device", subtitle="Simulated device"
        )
        device_group.add(self._settings_device_row)
        self._settings_backend_row = Adw.ActionRow(title="Backend", subtitle="mock")
        device_group.add(self._settings_backend_row)
        connection_row = Adw.ActionRow(title="Connection")
        button_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        button_box.set_valign(Gtk.Align.CENTER)
        connect_button = Gtk.Button(label="Connect")
        connect_button.connect("clicked", self._on_connect)
        disconnect_button = Gtk.Button(label="Disconnect")
        disconnect_button.connect("clicked", self._on_disconnect)
        button_box.append(connect_button)
        button_box.append(disconnect_button)
        connection_row.add_suffix(button_box)
        device_group.add(connection_row)
        page.add(device_group)

        recovery_group = Adw.PreferencesGroup(title="Keyboard recovery")
        factory_row = Adw.ActionRow(
            title="Restore factory keymap",
            subtitle=(
                "Rewrite the factory base matrix and clear custom Fn "
                "overrides (requires hardware writes to be enabled)"
            ),
        )
        factory_button = Gtk.Button(label="Restore")
        self._factory_restore_button = factory_button
        factory_button.set_valign(Gtk.Align.CENTER)
        factory_button.connect("clicked", self._on_factory_restore)
        factory_row.add_suffix(factory_button)
        recovery_group.add(factory_row)
        page.add(recovery_group)

        storage_group = Adw.PreferencesGroup(title="Storage")
        storage_group.add(
            Adw.ActionRow(
                title="Profiles file", subtitle=str(default_layouts_path())
            )
        )
        page.add(storage_group)

        diagnostics_group = Adw.PreferencesGroup(title="Diagnostics")
        self._debug_switch = Adw.SwitchRow(
            title="Debug logging",
            subtitle="Write detailed logs to the terminal when available, otherwise to the log file",
        )
        self._debug_switch.connect("notify::active", self._on_debug_toggled)
        diagnostics_group.add(self._debug_switch)
        log_row = Adw.ActionRow(title="Log file", subtitle=str(default_log_path()))
        log_row.set_subtitle_selectable(True)
        diagnostics_group.add(log_row)
        page.add(diagnostics_group)

        self._view_stack.add_titled(
            page, "settings", "Settings"
        ).set_icon_name("emblem-system-symbolic")

    def _build_actions(self) -> None:
        about_action = Gio.SimpleAction.new("about", None)
        about_action.connect("activate", self._on_about)
        self.add_action(about_action)

        reset_action = Gio.SimpleAction.new("reset-remaps", None)
        reset_action.connect("activate", lambda *_args: self._on_reset_remaps(None))
        self.add_action(reset_action)

        read_action = Gio.SimpleAction.new("read-device", None)
        read_action.connect("activate", lambda *_args: self._on_read_from_device(None))
        self.add_action(read_action)

        apply_action = Gio.SimpleAction.new("apply", None)
        apply_action.connect("activate", lambda *_args: self._on_apply(None))
        self.add_action(apply_action)

        connect_action = Gio.SimpleAction.new("connect", None)
        connect_action.connect("activate", lambda *_args: self._on_connect(None))
        self.add_action(connect_action)

        disconnect_action = Gio.SimpleAction.new("disconnect", None)
        disconnect_action.connect("activate", lambda *_args: self._on_disconnect(None))
        self.add_action(disconnect_action)

        undo_action = Gio.SimpleAction.new("undo", None)
        undo_action.connect("activate", lambda *_args: self._on_undo(None))
        self.add_action(undo_action)

        redo_action = Gio.SimpleAction.new("redo", None)
        redo_action.connect("activate", lambda *_args: self._on_redo(None))
        self.add_action(redo_action)

        delete_macro_action = Gio.SimpleAction.new(
            "macro-delete", GLib.VariantType.new("s")
        )
        delete_macro_action.connect(
            "activate",
            lambda _action, param: self._confirm_delete_macro(param.get_string()),
        )
        self.add_action(delete_macro_action)

        application = self.get_application()
        if application is not None:
            application.set_accels_for_action("win.undo", ["<Control>z"])
            application.set_accels_for_action("win.redo", ["<Control><Shift>z"])
            application.set_accels_for_action("win.apply", ["<Control>s"])

    # ------------------------------------------------------------------
    # Refresh
    # ------------------------------------------------------------------
    def _refresh_all(self) -> None:
        self._board.refresh()
        self._refresh_layout_controls()
        self._refresh_key_summary()
        self._refresh_layer_controls()
        self._refresh_macro_list()
        self._lighting_page.refresh()
        self._refresh_status()

    def _refresh_layer_controls(self) -> None:
        self._refreshing_layer = True
        try:
            layer = self._controller.current_layer
            self._base_layer_button.set_active(layer == LAYER_BASE)
            self._fn_layer_button.set_active(layer == LAYER_FN)
            self._fn_layer_button.set_visible(self._controller.has_fn_layer)
            self._compare_button.set_sensitive(self._controller.has_fn_layer)
        finally:
            self._refreshing_layer = False

    def _refresh_layout_controls(self) -> None:
        self._refreshing_profile = True
        try:
            # Rebuild model only when needed.
            names = [slot.name for slot in self._controller.layouts]
            # simple rebuild
            if getattr(self, "_layout_names_cache", None) != names:
                # Gtk.StringList has no clear; rebuild
                self._layout_model = Gtk.StringList.new(names)
                self._layout_dropdown.set_model(self._layout_model)
                self._layout_names_cache = list(names)
            idx = self._controller.active_layout_index
            if self._layout_dropdown.get_selected() != idx:
                self._layout_dropdown.set_selected(idx)
        finally:
            self._refreshing_profile = False
        locked = self._controller.active_layout_locked
        self._delete_layout_btn.set_sensitive(
            len(self._controller.layouts) > 1 and not locked
        )
        self._rename_layout_btn.set_sensitive(not locked)
        self._reset_layout_btn.set_sensitive(not locked)
        # A new profile already starts from the default, so duplicating the
        # read-only Default adds nothing.
        self._duplicate_layout_btn.set_sensitive(not locked)

    def _refresh_status(self) -> None:
        kind = self._controller.status_kind
        icon_name = _STATUS_ICONS.get(kind, _STATUS_ICONS["info"])
        set_widget_icon(self._status_icon, icon_name)
        self._status_label.set_text(self._controller.status_line())

        if hasattr(self, "_conn_label"):
            if self._controller.is_mock:
                conn_text, conn_class = "Simulated", "conn-sim"
            elif self._controller.connected:
                conn_text, conn_class = "Connected", "conn-on"
            else:
                conn_text, conn_class = "Not connected", "conn-off"
            self._conn_label.set_text(conn_text)
            for cls in ("conn-on", "conn-off", "conn-sim"):
                self._conn_dot.remove_css_class(cls)
            self._conn_dot.add_css_class(conn_class)

        pending = self._controller.pending
        self._refresh_availability()
        self._apply_button.set_label(
            "Send Layout to Keyboard" + (" •" if pending else "")
        )
        self._apply_button.set_tooltip_text(
            ("Unsaved changes in this profile. " if pending else "")
            + "Save the selected local profile and send it to the keyboard "
            "(hardware writes require explicit approval; read-back is not supported)"
        )
        self._reset_button.set_sensitive(
            self._editable and self._controller.keymap.is_modified
        )
        self._undo_button.set_sensitive(self._editable and self._controller.can_undo)
        self._redo_button.set_sensitive(self._editable and self._controller.can_redo)
        if hasattr(self, "_settings_device_row"):
            self._settings_device_row.set_subtitle(self._controller.device_name)
            self._settings_backend_row.set_subtitle(
                "mock (simulated)" if self._controller.is_mock else "hardware"
            )

    def _refresh_availability(self) -> None:
        """Enable the workbench only with a keyboard and an editable profile.

        Sensitivity is applied per page, not to the whole view stack:
        Settings (Connect/Disconnect, factory restore) must stay reachable
        exactly when there is no keyboard or the profile is read-only.
        """
        keyboard_ready = self._keyboard_ready()
        locked = self._controller.active_layout_locked
        self._editable = keyboard_ready and not locked
        for page in (
            getattr(self, "_keys_page", None),
            getattr(self, "_macros_page", None),
            getattr(self, "_lighting_page", None),
        ):
            if page is not None:
                page.set_sensitive(self._editable)
        if getattr(self, "_factory_restore_button", None) is not None:
            self._factory_restore_button.set_sensitive(keyboard_ready)
        # With no keyboard attached the profile controls are disabled too.
        for widget in (
            getattr(self, "_layout_dropdown", None),
            getattr(self, "_profile_actions_box", None),
        ):
            if widget is not None:
                widget.set_sensitive(keyboard_ready)
        # The read-only Default profile can still be (re)applied to the keyboard.
        self._apply_button.set_sensitive(keyboard_ready)
        if not keyboard_ready:
            from ..transport import gk65_config_permission_problem

            if gk65_config_permission_problem():
                self._banner.set_title("Keyboard permissions not set up")
                self._banner.set_button_label("How to fix")
            else:
                self._banner.set_title("Please plug in your keyboard")
                self._banner.set_button_label("Reconnect")
            self._banner.set_revealed(True)
        elif locked:
            self._banner.set_title(
                "The default profile is read-only. Create a profile to customize the keyboard."
            )
            self._banner.set_button_label("New Profile")
            self._banner.set_revealed(True)
        else:
            self._banner.set_revealed(False)

    def _refresh_key_summary(self) -> None:
        keymap = self._controller.keymap
        modified = keymap.modified_count
        disabled = 0
        for layer in self._controller.available_layers:
            for matrix_index, function in keymap.layer_overrides(layer).items():
                if function is None:
                    disabled += 1
        remap_word = "remap" if modified == 1 else "remaps"
        parts = [f"{modified} {remap_word}"]
        if self._controller.has_fn_layer:
            parts.append(f"{keymap.layer_modified_count(LAYER_FN)} on Fn")
        if disabled:
            parts.append(f"{disabled} disabled")
        if hasattr(self, "_remaps_button"):
            self._remaps_button.set_label(" · ".join(parts))
            self._remaps_button.set_sensitive(modified > 0)

        # Rebuild the per-key assignment list so the mapping is always visible.
        for row in self._assignment_rows:
            self._assignments_list.remove(row)
        self._assignment_rows.clear()
        for layer in (LAYER_BASE, LAYER_FN):
            if layer not in self._controller.available_layers:
                continue
            for matrix_index, function in sorted(
                keymap.layer_overrides(layer).items()
            ):
                physical = self._controller.layout.get(matrix_index)
                target = self._controller.function_label(function)
                row = Adw.ActionRow(
                    title=f"{physical.label}  →  {target}",
                    subtitle=LAYER_LABELS[layer],
                )
                reset = icon_button("edit-undo-symbolic")
                reset.set_valign(Gtk.Align.CENTER)
                reset.add_css_class("flat")
                reset.set_tooltip_text("Reset this key to its factory function")
                reset.connect(
                    "clicked",
                    lambda _button, i=matrix_index, l=layer: self._reset_single_key(i, l),
                )
                row.add_suffix(reset)
                self._assignments_list.append(row)
                self._assignment_rows.append(row)
        self._refresh_inspector()

    def _reset_single_key(self, matrix_index: int, layer: str) -> None:
        if self._controller.reset_key(matrix_index, layer):
            self._refresh_all()

    def _refresh_macro_list(self) -> None:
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

        self._sync_macro_content()

    def _sync_macro_content(self) -> None:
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

    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------
    def _on_change(self, event: ChangeEvent) -> None:
        if event.kind in ("keymap", "apply", "profile", "connection", "layer", "layout", "device", "backup"):
            self._board.refresh()
            self._refresh_layout_controls()
            self._refresh_key_summary()
            self._refresh_layer_controls()
        if event.kind in ("macros", "macro", "apply", "profile", "connection", "layout", "device"):
            self._refresh_macro_list()
        elif self._editor.macro_id is not None:
            self._editor.refresh()
        if event.kind in ("lighting", "apply", "profile", "connection", "layout", "device"):
            self._lighting_page.refresh()
        self._refresh_status()

        if self._controller.status_kind in ("error", "warning"):
            self._toast(self._controller.status, self._controller.status_kind)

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
        self._refresh_inspector()

    def _open_key_chooser(self, matrix_index: int, layer: str) -> None:
        from .key_chooser import KeyChooserDialog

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

    def _on_reset_remaps(self, _button: Gtk.Button | None) -> None:
        was_modified = (
            not self._controller.active_layout_locked
            and self._controller.keymap.is_modified
        )
        self._controller.reset_all_remaps()
        if was_modified:
            self._toast("All remaps reset")
            self._refresh_all()
        else:
            self._toast(self._controller.status, self._controller.status_kind)

    def _on_undo(self, _button: Gtk.Button | None) -> None:
        if self._controller.undo():
            self._refresh_all()
        else:
            self._toast(self._controller.status, "info")

    def _on_redo(self, _button: Gtk.Button | None) -> None:
        if self._controller.redo():
            self._refresh_all()
        else:
            self._toast(self._controller.status, "info")

    def _on_apply(self, _button: Gtk.Button | None) -> None:
        if self._controller.is_mock:
            self._do_apply(confirmed=False)
            return
        # Real keyboard: explicit confirmation replaces the CLI
        # --allow-write env var for GUI-initiated sends.
        dialog = Adw.AlertDialog(
            heading="Send this layout to your keyboard?",
            body=(
                "This overwrites the keyboard's onboard configuration with "
                "the selected profile. There is no read-back, but you can "
                "restore the factory keymap anytime in Settings."
            ),
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("send", "Send Layout")
        dialog.set_response_appearance("send", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")

        def on_response(_dialog: Adw.AlertDialog, response: str) -> None:
            if response == "send":
                self._do_apply(confirmed=True)

        dialog.connect("response", on_response)
        dialog.present(self)

    def _do_apply(self, confirmed: bool) -> None:
        if self._controller.apply(confirmed=confirmed):
            self._toast(self._controller.status)
            self._refresh_all()
        else:
            self._toast(self._controller.status, "error")

    def _on_read_from_device(self, _button: Gtk.Button | None) -> None:
        if self._controller.read_from_device():
            self._toast(self._controller.status)
            self._refresh_all()
        else:
            self._toast(self._controller.status, "error")

    def _on_layout_selected(self, dropdown: Gtk.DropDown, _pspec: object) -> None:
        if self._refreshing_profile:
            return
        idx = dropdown.get_selected()
        if idx == Gtk.INVALID_LIST_POSITION:
            return
        if idx == self._controller.active_layout_index:
            return
        if not self._controller.select_layout(idx):
            self._toast(self._controller.status, "error")
        self._refresh_all()

    def _on_rename_layout(self, _button: Gtk.Button) -> None:
        dialog = Adw.AlertDialog(heading="Rename Profile", body="Enter a name for the selected profile.")
        entry = Gtk.Entry(text=self._controller.active_layout_name)
        dialog.set_extra_child(entry)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("rename", "Rename")
        dialog.set_response_appearance("rename", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("rename")
        dialog.set_close_response("cancel")
        def on_response(_d, response):
            if response == "rename":
                if not self._controller.rename_active_layout(entry.get_text()):
                    self._toast(self._controller.status, "error")
                else:
                    self._refresh_layout_controls()
                    self._toast(self._controller.status)
        dialog.connect("response", on_response)
        dialog.present(self)

    def _on_duplicate_layout(self, _button: Gtk.Button) -> None:
        active = self._controller.active_layout_index
        targets = [
            (index, slot.name)
            for index, slot in enumerate(self._controller.layouts)
            if not slot.locked and index != active
        ]
        if not targets:
            self._toast("Create another profile first", "info")
            return
        names = [name for _, name in targets]
        dialog = Adw.AlertDialog(heading="Duplicate Profile", body="Copy the selected profile into another slot.")
        combo = Gtk.DropDown.new_from_strings(names)
        combo.set_selected(0)
        dialog.set_extra_child(combo)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("copy", "Copy")
        dialog.set_response_appearance("copy", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("copy")
        dialog.set_close_response("cancel")
        def on_response(_d, response):
            if response == "copy":
                selected = combo.get_selected()
                if selected == Gtk.INVALID_LIST_POSITION:
                    return
                tgt = targets[selected][0]
                if not self._controller.duplicate_layout(active, tgt):
                    self._toast(self._controller.status, "error")
                else:
                    self._toast(self._controller.status)
                    self._refresh_all()
        dialog.connect("response", on_response)
        dialog.present(self)

    def _on_factory_restore(self, _button: Gtk.Button) -> None:
        dialog = Adw.AlertDialog(
            heading="Restore the factory keymap on the keyboard?",
            body=(
                "This rewrites the factory base matrix on the keyboard and "
                "clears any custom Fn assignments. "
                "Your local profile is not changed."
            ),
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("restore", "Restore Keyboard")
        dialog.set_response_appearance("restore", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")

        def on_response(_dialog: Adw.AlertDialog, response: str) -> None:
            if response != "restore":
                return
            if self._controller.factory_restore(confirmed=True):
                self._toast(self._controller.status)
            else:
                self._toast(self._controller.status, "error")

        dialog.connect("response", on_response)
        dialog.present(self)

    def _on_reset_layout(self, _button: Gtk.Button) -> None:
        dialog = Adw.AlertDialog(
            heading=f"Reset “{self._controller.active_layout_name}”?",
            body="This clears key remaps, macros, and lighting settings in the selected local layout.",
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("reset", "Reset Profile")
        dialog.set_response_appearance("reset", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        def on_response(_d, response):
            if response == "reset":
                self._controller.reset_active_layout()
                self._toast(self._controller.status)
                self._refresh_all()
        dialog.connect("response", on_response)
        dialog.present(self)

    def _on_new_layout(self, _button: Gtk.Button | None) -> None:
        default_name = "New Profile"
        dialog = Adw.AlertDialog(
            heading="New Profile",
            body="Name the new profile. It starts empty.",
        )
        entry = Gtk.Entry(text=default_name)
        dialog.set_extra_child(entry)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("create", "Create")
        dialog.set_response_appearance("create", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("create")
        dialog.set_close_response("cancel")

        def on_response(_dialog: Adw.AlertDialog, response: str) -> None:
            if response != "create":
                return
            if self._controller.create_layout(entry.get_text()):
                self._toast(self._controller.status)
                self._refresh_all()
            else:
                self._toast(self._controller.status, "error")

        dialog.connect("response", on_response)
        dialog.present(self)

        def focus_entry() -> bool:
            entry.grab_focus()
            entry.select_region(0, len(default_name))
            return False

        GLib.idle_add(focus_entry)

    def _on_delete_layout(self, _button: Gtk.Button) -> None:
        name = self._controller.active_layout_name
        dialog = Adw.AlertDialog(
            heading=f"Delete “{name}”?",
            body="This removes the profile and its keybinds, macros and lighting from disk.",
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("delete", "Delete Profile")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")

        def on_response(_dialog: Adw.AlertDialog, response: str) -> None:
            if response == "delete":
                self._controller.delete_active_layout()
                self._toast(self._controller.status)
                self._refresh_all()

        dialog.connect("response", on_response)
        dialog.present(self)

    def _on_new_macro(self, _button: Gtk.Button) -> None:
        macro = self._controller.create_macro()
        if macro is not None:
            self._selected_macro_id = macro.id
            self._refresh_macro_list()
            self._toast(f"Created {macro.name}")

    def _on_macro_selected(
        self, _list: Gtk.ListBox, row: Gtk.ListBoxRow | None
    ) -> None:
        if self._refreshing_macros:
            return
        self._selected_macro_id = row.get_name() if row is not None else None
        self._sync_macro_content()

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

    def _on_connect(self, _button) -> None:
        if self._controller.connect():
            self._toast(self._controller.status)
        else:
            self._toast(self._controller.status, "error")
        self._refresh_status()

    def _on_debug_toggled(self, row: Adw.SwitchRow, _pspec: object) -> None:
        import logging

        logging.getLogger("gk65").setLevel(
            logging.DEBUG if row.get_active() else logging.INFO
        )

    def _on_disconnect(self, _button) -> None:
        self._controller.disconnect()
        self._toast(self._controller.status)
        self._refresh_status()

    def _on_about(self, _action: Gio.SimpleAction, _parameter: object) -> None:
        about = Adw.AboutDialog(
            application_name="GK65",
            application_icon="input-keyboard-symbolic",
            developer_name="GK65 Linux contributors",
            version=__version__,
            comments=(
                "Native key remapping and macro editor for the GK65 keyboard. "
                "This build uses a simulated device and never accesses hardware."
            ),
            license_type=Gtk.License.MIT_X11,
            developers=["GK65 Linux contributors"],
        )
        about.present(self)

    def _toast(self, message: str, kind: str = "info") -> None:
        if message == self._last_toast:
            return
        self._last_toast = message
        toast = Adw.Toast(title=message)
        toast.set_timeout(4 if kind in ("error", "warning") else 2)
        if kind in ("error", "warning"):
            toast.set_priority(Adw.ToastPriority.HIGH)
        self._toast_overlay.add_toast(toast)

        def clear_last() -> bool:
            if self._last_toast == message:
                self._last_toast = None
            return False

        GLib.timeout_add(4_500, clear_last)

    def _on_close(self, _window: Gtk.Window) -> bool:
        try:
            self._unsubscribe()
        except Exception:  # pragma: no cover - defensive
            pass
        return False
