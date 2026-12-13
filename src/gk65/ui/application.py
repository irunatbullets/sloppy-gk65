"""GTK application object and CSS setup."""

from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, Gio, Gtk  # noqa: E402

from ..appinfo import APP_ID  # noqa: E402
from ..application import AppController  # noqa: E402
from .window import MainWindow  # noqa: E402

_STYLE_FILE = Path(__file__).with_name("style.css")


class Gk65Application(Adw.Application):
    """Adwaita application entry point."""

    def __init__(self) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self.controller: AppController | None = None
        self._window: MainWindow | None = None

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        # Follow the system light/dark scheme (stock Adwaita): no forced
        # palette overrides - see ui/style.css.
        self._install_css()

    def _install_css(self) -> None:
        if not _STYLE_FILE.exists():
            return
        provider = Gtk.CssProvider()
        try:
            provider.load_from_data(_STYLE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return
        display = Gdk.Display.get_default()
        if display is None:
            return
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    def do_activate(self) -> None:
        if self._window is None:
            # Composition (backend/store choice, mock seeding) lives in
            # bootstrap so every frontend wires up identically. With no
            # keyboard attached the hardware backend simply fails to
            # connect and the window shows a "please plug in" state.
            from ..bootstrap import build_controller

            self.controller = build_controller(live_readout=True)
            self._window = MainWindow(self, self.controller)
            self._window.connect("destroy", self._on_window_destroyed)
        self._window.present()

    def _on_window_destroyed(self, _window: Gtk.Window) -> None:
        self._window = None
        self.quit()
