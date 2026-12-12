"""GTK application object and CSS setup."""

from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, Gio, Gtk  # noqa: E402

from ..appinfo import APP_ID  # noqa: E402
from ..application import AppController  # noqa: E402
from ..storage import JsonLayoutStore  # noqa: E402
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
        # The design target is the dark mockup (deep navy surfaces,
        # bright blue accent): always use the dark colour scheme and
        # let style.css override Adwaita's palette to match.
        Adw.StyleManager.get_default().set_color_scheme(
            Adw.ColorScheme.PREFER_DARK
        )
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
            import os
            backend_name = os.environ.get("GK65_BACKEND", "").strip().lower()
            if not backend_name:
                # Prefer the real keyboard. With none attached the hardware
                # backend simply fails to connect and the window shows a
                # "please plug in your keyboard" state with a reconnect
                # button. Set GK65_BACKEND=mock to work with the simulated
                # device instead.
                backend_name = "hardware"
            if backend_name == "hardware":
                from ..backend import HardwareKeyboardBackend
                device_path = os.environ.get("GK65_DEVICE_PATH")
                backend = HardwareKeyboardBackend(device_path=device_path)
            else:
                from ..backend import MockKeyboardBackend
                backend = MockKeyboardBackend()
            store = JsonLayoutStore()
            # A fresh installation starts with one read-only profile; the user
            # creates a profile to customize the keyboard.
            try:
                fresh = store.load_collection() is None
            except Exception:
                fresh = False
            if fresh:
                from ..storage import read_only_default_collection

                store.save_collection(read_only_default_collection())
            self.controller = AppController(store=store, backend=backend)
            if backend_name != "hardware":
                from ..model.keymap import LAYER_BASE, LAYER_FN

                # Seed the simulated device with the loaded layout so that
                # "read from keyboard" round-trips instead of wiping the editor.
                backend.connect()
                backend.write_keymap(
                    self.controller.keymap.function_assignments(LAYER_BASE),
                    LAYER_BASE,
                )
                if self.controller.has_fn_layer:
                    backend.write_keymap(
                        self.controller.keymap.function_assignments(LAYER_FN),
                        LAYER_FN,
                    )
            self._window = MainWindow(self, self.controller)
            self._window.connect("destroy", self._on_window_destroyed)
        self._window.present()

    def _on_window_destroyed(self, _window: Gtk.Window) -> None:
        self._window = None
        self.quit()
