"""Settings page: device/connection, recovery, storage, diagnostics."""

from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")

from gi.repository import Adw, Gtk  # noqa: E402


class SettingsPage(Adw.PreferencesPage):
    """The Settings page. Connection/factory actions are delegated to
    callbacks owned by the main window (they present dialogs)."""

    def __init__(
        self,
        controller,
        *,
        on_connect: Callable,
        on_disconnect: Callable,
        on_factory_restore: Callable,
    ) -> None:
        super().__init__()
        self._controller = controller
        self._on_connect = on_connect
        self._on_disconnect = on_disconnect
        self._on_factory_restore = on_factory_restore
        self._build_settings_page()

    def refresh_device_rows(self) -> None:
        """Sync the Device/Backend subtitles with controller state."""
        self._settings_device_row.set_subtitle(self._controller.device_name)
        self._settings_backend_row.set_subtitle(
            "mock (simulated)" if self._controller.is_mock else "hardware"
        )

    def _build_settings_page(self) -> None:
        page = self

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
        self.factory_restore_button = factory_button
        factory_button.set_valign(Gtk.Align.CENTER)
        factory_button.connect("clicked", self._on_factory_restore)
        factory_row.add_suffix(factory_button)
        recovery_group.add(factory_row)
        page.add(recovery_group)

        storage_group = Adw.PreferencesGroup(title="Storage")
        storage_group.add(
            Adw.ActionRow(
                title="Profiles file", subtitle=str(self._controller.app_paths()["layouts"])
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
        log_row = Adw.ActionRow(title="Log file", subtitle=str(self._controller.app_paths()["log"]))
        log_row.set_subtitle_selectable(True)
        diagnostics_group.add(log_row)
        page.add(diagnostics_group)


    def _on_debug_toggled(self, row: Adw.SwitchRow, _pspec: object) -> None:
        import logging

        logging.getLogger("gk65").setLevel(
            logging.DEBUG if row.get_active() else logging.INFO
        )
