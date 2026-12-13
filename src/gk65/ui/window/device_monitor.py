"""Filesystem hotplug watching for the GK65 hidraw nodes.

This is purely a UI-layer GLib concern (watching ``/sys/class/hidraw``
for creation/deletion); deciding what presence *means* (connect,
disconnect, refresh) stays with the controller via
``refresh_device_presence``.
"""

from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Gio", "2.0")

from gi.repository import Gio  # noqa: E402


class HidrawDeviceMonitor:
    """Watch /sys/class/hidraw and invoke a callback on device changes."""

    def __init__(self, on_change: Callable[[], None]) -> None:
        self._on_change = on_change
        self._monitor: Gio.FileMonitor | None = None

    @property
    def is_running(self) -> bool:
        return self._monitor is not None

    def start(self) -> bool:
        """Begin watching; return False if the directory can't be watched."""
        try:
            directory = Gio.File.new_for_path("/sys/class/hidraw")
            monitor = directory.monitor_directory(Gio.FileMonitorFlags.NONE, None)
        except Exception:
            return False
        monitor.connect("changed", self._on_directory_changed)
        self._monitor = monitor
        return True

    def stop(self) -> None:
        if self._monitor is not None:
            self._monitor.cancel()
            self._monitor = None

    def _on_directory_changed(self, _monitor, _file, _other, event_type) -> None:
        if event_type in (
            Gio.FileMonitorEvent.CREATED,
            Gio.FileMonitorEvent.DELETED,
            Gio.FileMonitorEvent.MOVED_IN,
            Gio.FileMonitorEvent.MOVED_OUT,
        ):
            self._on_change()
