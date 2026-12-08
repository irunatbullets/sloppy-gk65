"""Frozen-application entry point.

PyInstaller runs this file as ``__main__``, outside the ``gk65`` package, so it
imports the package entry point instead of relying on relative imports.
"""

import os

from gk65.__main__ import main

if __name__ == "__main__":
    if os.environ.get("GK65_FROZEN_DEBUG"):
        import gi

        gi.require_version("Gtk", "4.0")
        from gi.repository import Gtk

        print(
            "gi", gi.__version__,
            "gtk", Gtk.get_major_version(), Gtk.get_minor_version(), Gtk.get_micro_version(),
        )
        print("init_check", Gtk.init_check())
        raise SystemExit(0)
    raise SystemExit(main())
