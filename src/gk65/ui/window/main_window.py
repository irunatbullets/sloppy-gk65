"""Main application window: shell, header/status chrome, dialogs,
and refresh orchestration. Page contents live in keys_page,
macros_page, and settings_page; device presence and the live
keypress readout are controller-owned services."""

from __future__ import annotations

import os

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Pango", "1.0")

from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402
from ..icons import icon_button, icon_image, set_widget_icon  # noqa: E402

from ...appinfo import __version__  # noqa: E402
from ...application import AppController, ChangeEvent  # noqa: E402
from ...model.keymap import LAYER_BASE, LAYER_FN, LAYER_LABELS  # noqa: E402
from .device_monitor import HidrawDeviceMonitor  # noqa: E402
from .keys_page import KeysPage  # noqa: E402
from ..lighting_page import LightingPage  # noqa: E402
from .macros_page import MacrosPage  # noqa: E402
from .settings_page import SettingsPage  # noqa: E402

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
        self._keys_page = KeysPage(
            self._controller, on_refresh_all=self._refresh_all
        )
        self._view_stack.add_titled(
            self._keys_page, "keys", "Keyboard"
        ).set_icon_name("input-keyboard-symbolic")
        self._macros_page = MacrosPage(self._controller, on_toast=self._toast)
        self._view_stack.add_titled(
            self._macros_page, "macros", "Macros"
        ).set_icon_name("document-edit-symbolic")
        self._build_lighting_page()
        self._settings_page = SettingsPage(
            self._controller,
            on_connect=self._on_connect,
            on_disconnect=self._on_disconnect,
            on_factory_restore=self._on_factory_restore,
        )
        self._view_stack.add_titled(
            self._settings_page, "settings", "Settings"
        ).set_icon_name("emblem-system-symbolic")
        self._build_shell()

        self._view_stack.set_visible_child_name("keys")
        self.set_content(self._toast_overlay)

        self._build_actions()
        self._unsubscribe = self._controller.subscribe(self._on_change)

        # Connecting is a mock-only operation; it never touches hardware.
        if not self._controller.connected:
            self._controller.connect()
        self._refresh_all()
        opened = self._controller.start_live_readout()
        self._keys_page.set_readout_availability(
            bool(opened), self._controller.live_readout_opened_paths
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
        if not self._controller.keyboard_ready():
            if self._controller.device_diagnostics().get("permission_problem"):
                self._show_permission_fix()
            else:
                self._reconnect_device()
        else:
            self._on_new_layout(None)

    def _show_permission_fix(self) -> None:
        """First-run help: install the one-time udev rule via terminal."""
        setup_command = str(
            self._controller.device_diagnostics().get("udev_setup_command", "")
        )
        dialog = Adw.AlertDialog(
            heading="Allow the app to talk to your keyboard",
            body=(
                "Linux blocks the keyboard's configuration channel by "
                "default. Run this once in a terminal, enter your "
                "password when asked, then replug the keyboard:"
            ),
        )
        command_label = Gtk.Label(label=setup_command)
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
                    display.get_clipboard().set_text(setup_command)
                    self._toast("Command copied - paste it in a terminal")

        dialog.connect("response", on_response)
        dialog.present(self)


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
        self._device_monitor = None
        if (
            self._controller.is_mock
            and os.environ.get("GK65_BACKEND", "").strip().lower() == "mock"
        ):
            return
        monitor = HidrawDeviceMonitor(on_change=self._sync_device_presence)
        if monitor.start():
            self._device_monitor = monitor

    def _sync_device_presence(self) -> None:
        if self._device_monitor is None:
            return
        self._controller.refresh_device_presence()
        self._refresh_all()

    def _show_physical_key(self, name: str, value: int, code: int = 0) -> bool:
        # Macro recording taps the same passive stream: while the
        # macro editor is recording, events also become macro steps.
        editor = self._macros_page.editor
        if editor is not None and editor.is_recording:
            editor.record_event(code, value)
        self._keys_page.show_physical_key(name, value, code)
        return False

    def _on_window_destroy(self, _widget) -> None:
        editor = self._macros_page.editor
        if editor is not None:
            editor.stop_recording()
        self._controller.stop_live_readout()
        if getattr(self, "_device_monitor", None) is not None:
            self._device_monitor.stop()
            self._device_monitor = None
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




    def _build_lighting_page(self) -> None:
        page = LightingPage(self._controller, on_toast=self._toast)
        self._lighting_page = page
        self._view_stack.add_titled(page, "lighting", "Lighting").set_icon_name(
            "display-brightness-symbolic"
        )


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
        self._keys_page.board.refresh()
        self._refresh_layout_controls()
        self._refresh_key_summary()
        self._keys_page.refresh_layer_controls()
        self._macros_page.refresh()
        self._lighting_page.refresh()
        self._refresh_status()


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
        self._settings_page.refresh_device_rows()

    def _refresh_availability(self) -> None:
        """Enable the workbench only with a keyboard and an editable profile.

        Sensitivity is applied per page, not to the whole view stack:
        Settings (Connect/Disconnect, factory restore) must stay reachable
        exactly when there is no keyboard or the profile is read-only.
        """
        keyboard_ready = self._controller.keyboard_ready()
        locked = self._controller.active_layout_locked
        self._editable = keyboard_ready and not locked
        for page in (
            getattr(self, "_keys_page", None),
            getattr(self, "_macros_page", None),
            getattr(self, "_lighting_page", None),
        ):
            if page is not None:
                page.set_sensitive(self._editable)
        self._settings_page.factory_restore_button.set_sensitive(keyboard_ready)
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
            if self._controller.device_diagnostics().get("permission_problem"):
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
        self._keys_page.refresh_inspector()

    def _reset_single_key(self, matrix_index: int, layer: str) -> None:
        if self._controller.reset_key(matrix_index, layer):
            self._refresh_all()


    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------
    def _on_change(self, event: ChangeEvent) -> None:
        if event.kind == "physical_key":
            GLib.idle_add(
                self._show_physical_key, event.key_name, event.key_value, event.key_code
            )
            return
        if event.kind in ("keymap", "apply", "profile", "connection", "layer", "layout", "device", "backup"):
            self._keys_page.board.refresh()
            self._refresh_layout_controls()
            self._refresh_key_summary()
            self._keys_page.refresh_layer_controls()
        if event.kind in ("macros", "macro", "apply", "profile", "connection", "layout", "device"):
            self._macros_page.refresh()
        elif self._macros_page.editor.macro_id is not None:
            self._macros_page.editor.refresh()
        if event.kind in ("lighting", "apply", "profile", "connection", "layout", "device"):
            self._lighting_page.refresh()
        self._refresh_status()

        if self._controller.status_kind in ("error", "warning"):
            self._toast(self._controller.status, self._controller.status_kind)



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


    def _on_connect(self, _button) -> None:
        if self._controller.connect():
            self._toast(self._controller.status)
        else:
            self._toast(self._controller.status, "error")
        self._refresh_status()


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
